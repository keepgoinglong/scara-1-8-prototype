/**
 * @file    main.c
 * @brief   四轴（SCARA RPRR）步进控制 + 舵机夹爪固件  STM32F103C8T6
 *
 * 轴定义（与 robot_panel.ps1 / README 对应）
 *   J1  大臂 θ2  STEP=PA0  DIR=PB0    800 步/圈 @1/4 → 2.222 步/°
 *   J2  底座 θ1  STEP=PA1  DIR=PB1    3:1 同步带 + 1/16 → 26.667 步/°（待上机复核）
 *   J3  升降丝杆 STEP=PA2  DIR=PB10   T8×2 导程 2mm → 800 步/mm @1/8
 *   J4  小臂 θ3  STEP=PA3  DIR=PB11   800 步/圈 @1/4 → 2.222 步/°
 *   公共 EN=PB13（急停硬件接地，MCU 不驱动）  MS1=PB6 MS2=PB7（高=1/16）
 *   UART1 PA9/PA10 115200
 *   TMC2209 单线 UART：PDN_UART 经 1kΩ 汇总 → PB12（软串口，默认，可改宏）
 *
 * 指令
 *   E <0|1>          失能/使能标志
 *   V <步/s>         全局速度上限        V1..V4 <步/s> 分轴速度
 *   A <步/s^2>       全局加速度          A1..A4 <步/s^2> 分轴加速度
 *   M<轴> <步数>     相对定位（运动中拒绝，回 ERR BUSY）
 *   G <x> <y> <z>    直角坐标移动（★由上位机反解，固件不用）
 *   S                全部停止（瞬时）
 *   P                状态：STAT P1=.. T1=.. EN=.. V=..
 *   K                紧凑状态：K p1 p2 p3 p4 t1 t2 t3 t4 en
 *   Z                四轴位置清零（静止时）
 *   X<轴> <步数>     直接设定位置计数（静止时）
 *   MS <n>           细分（TMC 用 MS 6 = 1/16）
 *   TMC / TMCR / TMCW / TMCPDN / TMCIHOLD   TMC2209 UART 扫描/读写/配置
 */
#include "stm32f10x.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NAXIS           4
#define TICK_HZ         100000U
#define TICK_PER_MS     (TICK_HZ / 1000U)
#define MAX_FREQ        16000U
#define MIN_FREQ        10U
#define CREEP_FREQ      50U

/* ===== J2 底座回转硬限位 =====
   线束限制：底座任何情况下不得超过 ±90°
   ★ 2026-12-01 按物理结构 3:1 同步带修正（原 80 步/° = 9:1 与实物不符）：
     电机 1/16 = 3200 步/圈 → 3:1 输出 9600 步/圈 = 26.667 步/°
     ★ 上机复核：发 M2 2400 应转约 90°；若只转 30°，说明实为 9:1，
       改回 LIM_J2_STEPS 7000 并同步面板 $SPD_TH1 = 80。
   ±90° = ±2400 步；取 ±2300 步（±86.25°），留安全余量 */
#define LIM_J2_STEPS    2300

/* ===== J1 肘部硬限位 =====
   线束限制：±120°；实测 2.222 步/°（800 步/圈）
   ±120° = ±266.7 步；取 ±265 步（±119.25°） */
#define LIM_J1_STEPS    265

/* ===== J4 小臂硬限位 =====
   实测：400 步 = 180° -> 800 步/圈，2.222 步/°
   ±120° = ±266.7 步；取 ±265 步（±119.25°） */
#define LIM_J4_STEPS    265

/* ===== Z 升降软限位（相对零点）=====
   行程 184 mm，留余量取 0 ~ 174 mm
   ★ 实测 800 步/mm（1/8 细分）：174 mm × 800 = 139200 步 */
#define LIM_Z_MAX       139200L      /* 174 mm @800 步/mm */
#define LIM_Z_MIN       0L

static GPIO_TypeDef *STEP_PORT[NAXIS] = {GPIOA, GPIOA, GPIOA, GPIOA};
static const uint16_t STEP_PIN[NAXIS] = {GPIO_Pin_0, GPIO_Pin_1, GPIO_Pin_2, GPIO_Pin_3};
static GPIO_TypeDef *DIR_PORT[NAXIS]  = {GPIOB, GPIOB, GPIOB, GPIOB};
static const uint16_t DIR_PIN[NAXIS]  = {GPIO_Pin_0, GPIO_Pin_1, GPIO_Pin_10, GPIO_Pin_11};

#define EN_HARDWIRED  1      /* 1=EN 由急停硬件接地，MCU 不再驱动该脚 */
#define EN_PORT   GPIOB
#define EN_PIN    GPIO_Pin_13
#define MS1_PORT  GPIOB
#define MS1_PIN   GPIO_Pin_6
#define MS2_PORT  GPIOB
#define MS2_PIN   GPIO_Pin_7

/* ================= TMC2209 单线 UART（试验性） =================
   接线：4 片 TMC2209 的 PDN_UART 各经 1kΩ 汇总到 STM32 PB12（默认）。
   使用前提与限制：
   - 命令仅限静止时使用（一次事务阻塞主循环 1~2 ms）。
   - 先发 `TMC` 扫描地址 0..3：能读到 IFCNT 说明链路通。
   - 四片驱动共用 MS1/MS2(PB6/PB7)，若各模块未单独改地址焊盘，
     四片 UART 地址相同，总线上会互相冲突——此时需硬件层分开地址。
   - GCONF 用读-改-写保护其它位（尤其 I_scale_analog=1，防止电流失控）。
   - IHOLD/IRUN 会覆盖 Vref 模拟电流设定，改写前务必确认电流限值。
   协议：主机写 8 字节 / 读请求 4 字节，应答 8 字节，CRC8 多项式 0x07，
         8N1、LSB first、115200。 */
#define TMC_UART_EN     1
#define TMC_UART_GPIO   GPIOB
#define TMC_UART_PIN    GPIO_Pin_12
#define TMC_BAUD        115200U

static volatile int32_t  pos[NAXIS];
static volatile uint32_t acc[NAXIS];
static volatile uint32_t f_cur[NAXIS];
static volatile uint32_t f_tgt[NAXIS];
static volatile int32_t  todo[NAXIS];
static volatile uint8_t  pulse[NAXIS];
static volatile uint32_t sq_hz[NAXIS];       /* 自检方波频率，0=关 */
static volatile uint32_t sq_per[NAXIS];      /* 半周期 tick 数 */
static volatile uint32_t sq_cnt[NAXIS];
static volatile uint8_t  sq_lvl[NAXIS];
static volatile uint32_t ramp_acc[NAXIS];    /* 加减速千分累加器 */
static volatile uint32_t g_ms = 0;           /* 系统毫秒计数 */

/* ================= 末端执行器：连续旋转舵机 (TIM1_CH1 / PA8) ================= */
#define SVO_NEUTRAL_US     1500
#define SVO_DPS_FWD        111.5f
#define SVO_DPS_REV        103.5f
#define SVO_KEEPALIVE_MS   400U
#define SVO_MAX_DEG        720.0f
#define SVO_US_PER_UNIT    (2000.0f/180.0f)

static volatile uint8_t  svo_en     = 0;
static volatile uint8_t  svo_speed  = 40;
static volatile int8_t   svo_dir    = 0;
static volatile uint32_t svo_lastjog= 0;
static volatile uint8_t  svo_busy   = 0;
static volatile int8_t   svo_mdir   = 0;
static volatile uint32_t svo_start  = 0, svo_dur = 0;
static volatile float    svo_pos    = 0.0f, svo_tgt = 0.0f;
static volatile uint8_t  svo_tk10   = 0;
static volatile uint16_t svo_cur    = 1500;   /* 当前脉宽 */
static volatile uint16_t svo_dst    = 1500;   /* 目标脉宽 */
static volatile uint16_t svo_open   = 1650;   /* 展开脉宽 */
static volatile uint16_t svo_close  = 1350;   /* 收起脉宽 */

static volatile uint32_t v_nom     = 2000;
static volatile uint32_t v_ax[NAXIS] = {2000, 2000, 2000, 2000};

/* 各轴方向取反：1 = 与硬件默认相反
   J3（索引2）实测 M3 正数向下，取反使其向上 */
static const uint8_t DIR_INV[NAXIS] = {0, 0, 1, 0};

/* ===== 分轴加速度（步/s²）=====
   J1 大臂 / J2 底座 / J4 小臂：2000（审计实测安全值，A=5000 曾致掉电复位）
   J3 升降：4000（2026-12 指示文档，加快 Z 轴响应；若掉电复位再降回 2000） */
static volatile uint32_t accel_ax[NAXIS] = {2000, 2000, 4000, 2000};

static volatile uint8_t  enabled   = 1;      /* EN 硬件接地，上电即"使能" */
static volatile uint16_t t_ms      = 0;
static volatile uint8_t  ms_flag   = 0;
static volatile uint8_t  tick_pend = 0;   /* 待补执行 1ms 规划次数 */

#define RXBUF_SIZE 128
static volatile uint8_t  rxbuf[RXBUF_SIZE];
static volatile uint16_t rx_head = 0, rx_tail = 0;

/* ---------------- 舵机底层 ---------------- */
static uint16_t svo_clamp(float us)
{
    if (us < 500.0f)  us = 500.0f;
    if (us > 2500.0f) us = 2500.0f;
    return (uint16_t)(us + 0.5f);
}

static void Servo_SetPulse(uint16_t us)
{
    if (us < 500U)  us = 500U;
    if (us > 2500U) us = 2500U;
    svo_cur = us;
    TIM_SetCompare1(TIM1, us);
}

static void Servo_Enable(void)
{
    if (!svo_en) {
        TIM_CtrlPWMOutputs(TIM1, ENABLE);
        TIM_Cmd(TIM1, ENABLE);
        svo_en = 1;
    }
}

static void Servo_Disable(void)
{
    if (svo_en) {
        TIM_Cmd(TIM1, DISABLE);
        TIM_CtrlPWMOutputs(TIM1, DISABLE);
        svo_en = 0;
    }
}

static void Servo_PWM_Init(void)
{
    TIM_TimeBaseInitTypeDef tb;
    TIM_OCInitTypeDef oc;
    GPIO_InitTypeDef g;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_TIM1 | RCC_APB2Periph_GPIOA, ENABLE);

    g.GPIO_Pin   = GPIO_Pin_8;
    g.GPIO_Mode  = GPIO_Mode_AF_PP;
    g.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &g);

    tb.TIM_Prescaler     = 72 - 1;      /* 1 MHz */
    tb.TIM_Period        = 20000 - 1;   /* 20 ms = 50 Hz */
    tb.TIM_CounterMode   = TIM_CounterMode_Up;
    tb.TIM_ClockDivision = TIM_CKD_DIV1;
    tb.TIM_RepetitionCounter = 0;
    TIM_TimeBaseInit(TIM1, &tb);

    oc.TIM_OCMode      = TIM_OCMode_PWM1;
    oc.TIM_OutputState = TIM_OutputState_Enable;
    oc.TIM_Pulse       = SVO_NEUTRAL_US;
    oc.TIM_OCPolarity  = TIM_OCPolarity_High;
    TIM_OC1Init(TIM1, &oc);
    TIM_OC1PreloadConfig(TIM1, TIM_OCPreload_Enable);
    TIM_ARRPreloadConfig(TIM1, ENABLE);

    /* 上电不启动，等第一条舵机指令 */
}

/* 点动写脉宽：同时把渐变目标对齐到当前值，
   防止 Servo_Task10ms 的 GO/GC 渐变把点动脉宽拉回 */
static void Servo_WriteDir(void)
{
    float us = (float)SVO_NEUTRAL_US + (float)svo_dir * (float)svo_speed * SVO_US_PER_UNIT;
    Servo_SetPulse(svo_clamp(us));
    svo_dst = svo_cur;
    Servo_Enable();
}

/* 每 10ms 调用 */
static void Servo_Task10ms(void)
{
    /* 夹爪脉宽平滑渐变：每 10ms 走 3us（1650<->1350 全程约 1 s） */
    if (svo_cur != svo_dst) {
        if (svo_cur < svo_dst) {
            svo_cur = (uint16_t)((svo_dst - svo_cur > 3U) ? (svo_cur + 3U) : svo_dst);
        } else {
            svo_cur = (uint16_t)((svo_cur - svo_dst > 3U) ? (svo_cur - 3U) : svo_dst);
        }
        TIM_SetCompare1(TIM1, svo_cur);
        Servo_Enable();
    }
    if (svo_dir != 0 && (g_ms - svo_lastjog) > SVO_KEEPALIVE_MS) {
        svo_dir = 0;
        Servo_SetPulse(SVO_NEUTRAL_US);
        svo_dst = SVO_NEUTRAL_US;     /* 同步渐变目标，避免把点动脉宽拉回旧目标 */
    }
    if (svo_busy) {
        float dps = (svo_mdir > 0) ? SVO_DPS_FWD : SVO_DPS_REV;
        svo_pos += (float)svo_mdir * dps * 0.01f;
        if (svo_pos >  SVO_MAX_DEG) svo_pos =  SVO_MAX_DEG;
        if (svo_pos < -SVO_MAX_DEG) svo_pos = -SVO_MAX_DEG;
        if ((g_ms - svo_start) >= svo_dur) {
            svo_busy = 0;
            svo_mdir = 0;
            svo_pos  = svo_tgt;
            Servo_SetPulse(SVO_NEUTRAL_US);
        }
    }
}

/* 开机最先执行：把 STEP 引脚先配置为下拉输入，
   避免芯片从上电到主初始化之间引脚悬空拾取噪声 */
static void Pins_Safe_Init(void)
{
    GPIO_InitTypeDef g;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    g.GPIO_Pin   = STEP_PIN[0] | STEP_PIN[1] | STEP_PIN[2] | STEP_PIN[3];
    g.GPIO_Mode  = GPIO_Mode_IPD;          /* 输入下拉：STEP 被钉在低电平 */
    g.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_Init(GPIOA, &g);

    g.GPIO_Pin   = DIR_PIN[0] | DIR_PIN[1] | DIR_PIN[2] | DIR_PIN[3];
    g.GPIO_Mode  = GPIO_Mode_IPD;
    GPIO_Init(GPIOB, &g);
}
/* ---------------- TMC2209 软串口底层 ---------------- */
#if TMC_UART_EN
/* TIM2 9 MHz 自由计时（32 位），用于软串口位定时；复位后无其他用途 */
#define TMC_TICK_HZ     9000000U

static void TMC_TimeInit(void)
{
    TIM_TimeBaseInitTypeDef t;
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM2, ENABLE);
    t.TIM_Prescaler     = 8 - 1;            /* 72MHz / 8 = 9MHz */
    t.TIM_Period        = 0xFFFF;           /* 16 位 CNT，配合无符号回绕比较（延时 < 7.3 ms） */
    t.TIM_CounterMode   = TIM_CounterMode_Up;
    t.TIM_ClockDivision = TIM_CKD_DIV1;
    t.TIM_RepetitionCounter = 0;
    TIM_TimeBaseInit(TIM2, &t);
    TIM_Cmd(TIM2, ENABLE);
}

static void tmc_delay(uint32_t ticks)
{
    uint16_t s = (uint16_t)TIM2->CNT;
    while ((uint16_t)((uint16_t)TIM2->CNT - s) < (uint16_t)ticks) { }
}

static void tmc_pin_mode(GPIOMode_TypeDef mode)
{
    GPIO_InitTypeDef g;
    g.GPIO_Pin   = TMC_UART_PIN;
    g.GPIO_Mode  = mode;
    g.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(TMC_UART_GPIO, &g);
}

static void tmc_tx_byte(uint8_t b)
{
    uint8_t i;
    uint32_t bit = TMC_TICK_HZ / TMC_BAUD;
    GPIO_ResetBits(TMC_UART_GPIO, TMC_UART_PIN);        /* 起始位 */
    tmc_delay(bit);
    for (i = 0; i < 8; i++) {                           /* LSB first */
        if (b & 1U) GPIO_SetBits(TMC_UART_GPIO, TMC_UART_PIN);
        else        GPIO_ResetBits(TMC_UART_GPIO, TMC_UART_PIN);
        tmc_delay(bit);
        b >>= 1;
    }
    GPIO_SetBits(TMC_UART_GPIO, TMC_UART_PIN);          /* 停止位 */
    tmc_delay(bit);
}

static int tmc_rx_byte(uint8_t *out)
{
    uint8_t  i, v = 0;
    uint32_t bit = TMC_TICK_HZ / TMC_BAUD;
    uint16_t t0  = (uint16_t)TIM2->CNT;
    uint16_t to  = (uint16_t)(bit * 800U);              /* 约 6.9 ms 超时（16 位无符号回绕安全） */

    while (GPIO_ReadInputDataBit(TMC_UART_GPIO, TMC_UART_PIN) == Bit_SET) {
        if ((uint16_t)((uint16_t)TIM2->CNT - t0) > to) return 0;
    }
    tmc_delay(bit + bit / 2);                           /* 跳过起始位，对准 bit0 中心 */
    for (i = 0; i < 8; i++) {
        if (GPIO_ReadInputDataBit(TMC_UART_GPIO, TMC_UART_PIN) == Bit_SET)
            v |= (uint8_t)(1U << i);
        tmc_delay(bit);
    }
    *out = v;
    return 1;
}

static uint8_t tmc_crc8(const uint8_t *d, uint8_t n)
{
    uint8_t c = 0, i;
    while (n--) {
        c ^= *d++;
        for (i = 0; i < 8; i++)
            c = (c & 0x80U) ? (uint8_t)((c << 1) ^ 0x07U) : (uint8_t)(c << 1);
    }
    return c;
}

static void tmc_write_reg(uint8_t addr, uint8_t reg, uint32_t val)
{
    uint8_t d[8], i;
    d[0] = 0x05;
    d[1] = addr;
    d[2] = (uint8_t)(reg | 0x80U);          /* bit7=1 写 */
    d[3] = (uint8_t)(val >> 24);
    d[4] = (uint8_t)(val >> 16);
    d[5] = (uint8_t)(val >> 8);
    d[6] = (uint8_t)val;
    d[7] = tmc_crc8(d, 7U);
    tmc_pin_mode(GPIO_Mode_Out_PP);
    for (i = 0; i < 8; i++) tmc_tx_byte(d[i]);
    tmc_pin_mode(GPIO_Mode_IPU);
}

static int tmc_read_reg(uint8_t addr, uint8_t reg, uint32_t *val)
{
    uint8_t d[4], r[8], i;
    d[0] = 0x05;
    d[1] = addr;
    d[2] = reg;                             /* bit7=0 读 */
    d[3] = tmc_crc8(d, 3U);
    tmc_pin_mode(GPIO_Mode_Out_PP);
    for (i = 0; i < 4; i++) tmc_tx_byte(d[i]);
    tmc_pin_mode(GPIO_Mode_IPU);
    for (i = 0; i < 8; i++)
        if (!tmc_rx_byte(&r[i])) return 0;
    if (tmc_crc8(r, 7U) != r[7]) return 0;
    *val = ((uint32_t)r[3] << 24) | ((uint32_t)r[4] << 16)
         | ((uint32_t)r[5] << 8)  | (uint32_t)r[6];
    return 1;
}

static void TMC_Scan(void)
{
    uint8_t  a, found = 0;
    uint32_t v;
    for (a = 0; a < 4; a++) {
        if (tmc_read_reg(a, 0x02U, &v)) {       /* IFCNT */
            printf("TMC%d OK IFCNT=%lu\r\n", (int)a, (unsigned long)v);
            found = 1;
        } else {
            printf("TMC%d no-reply\r\n", (int)a);
        }
    }
    if (!found) printf("TMC scan: no device (check wiring/pin/addr)\r\n");
}
#endif /* TMC_UART_EN */

/* ---------------- 初始化 ---------------- */
static void GPIO_Init_All(void)
{
    GPIO_InitTypeDef g;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    g.GPIO_Mode  = GPIO_Mode_Out_PP;
    g.GPIO_Speed = GPIO_Speed_50MHz;

    g.GPIO_Pin = STEP_PIN[0] | STEP_PIN[1] | STEP_PIN[2] | STEP_PIN[3];
    GPIO_Init(GPIOA, &g);

    g.GPIO_Pin = DIR_PIN[0] | DIR_PIN[1] | DIR_PIN[2] | DIR_PIN[3];
    GPIO_Init(GPIOB, &g);

#if EN_HARDWIRED
    /* EN 由急停按钮硬件接地，MCU 不得驱动该脚，否则与地线冲突 */
    g.GPIO_Pin  = EN_PIN;
    g.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(GPIOB, &g);
#else
    g.GPIO_Pin  = EN_PIN;
    g.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_Init(GPIOB, &g);
#endif

    /* MS1/MS2 = 高 → TMC2209 焊盘默认 1/16（是否生效以实测为准） */
    g.GPIO_Mode = GPIO_Mode_Out_PP;
    g.GPIO_Pin  = MS1_PIN | MS2_PIN;
    GPIO_Init(GPIOB, &g);
    GPIO_SetBits(GPIOB, MS1_PIN | MS2_PIN);

#if TMC_UART_EN
    /* TMC2209 PDN_UART 总线：默认上拉输入（高阻），发命令时切换输出 */
    g.GPIO_Pin   = TMC_UART_PIN;
    g.GPIO_Mode  = GPIO_Mode_IPU;
    g.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(TMC_UART_GPIO, &g);
#endif

    GPIO_ResetBits(GPIOB, DIR_PIN[0] | DIR_PIN[1] | DIR_PIN[2] | DIR_PIN[3]);
#if !EN_HARDWIRED
    GPIO_SetBits(EN_PORT, EN_PIN);          /* 默认失能 */
#endif

    /* PC13 LED */
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC, ENABLE);
    g.GPIO_Pin  = GPIO_Pin_13;
    g.GPIO_Mode = GPIO_Mode_Out_PP;
    g.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_Init(GPIOC, &g);
    GPIO_SetBits(GPIOC, GPIO_Pin_13);
}

static void USART1_Init(uint32_t baud)
{
    GPIO_InitTypeDef  g;
    USART_InitTypeDef u;
    NVIC_InitTypeDef  n;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_USART1 | RCC_APB2Periph_GPIOA, ENABLE);

    g.GPIO_Pin = GPIO_Pin_9;  g.GPIO_Mode = GPIO_Mode_AF_PP;  g.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &g);
    g.GPIO_Pin = GPIO_Pin_10; g.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(GPIOA, &g);

    u.USART_BaudRate = baud;
    u.USART_WordLength = USART_WordLength_8b;
    u.USART_StopBits = USART_StopBits_1;
    u.USART_Parity = USART_Parity_No;
    u.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
    u.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;
    USART_Init(USART1, &u);

    USART_ITConfig(USART1, USART_IT_RXNE, ENABLE);
    n.NVIC_IRQChannel = USART1_IRQn;
    n.NVIC_IRQChannelPreemptionPriority = 2;
    n.NVIC_IRQChannelSubPriority = 0;
    n.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&n);
    USART_Cmd(USART1, ENABLE);
}

static void TIM3_Init(void)
{
    TIM_TimeBaseInitTypeDef t;
    NVIC_InitTypeDef n;
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);

    t.TIM_Prescaler = 72 - 1;
    t.TIM_Period    = 10 - 1;
    t.TIM_CounterMode = TIM_CounterMode_Up;
    t.TIM_ClockDivision = TIM_CKD_DIV1;
    t.TIM_RepetitionCounter = 0;
    TIM_TimeBaseInit(TIM3, &t);
    TIM_ClearITPendingBit(TIM3, TIM_IT_Update);
    TIM_ITConfig(TIM3, TIM_IT_Update, ENABLE);

    n.NVIC_IRQChannel = TIM3_IRQn;
    n.NVIC_IRQChannelPreemptionPriority = 0;
    n.NVIC_IRQChannelSubPriority = 0;
    n.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&n);
    TIM_Cmd(TIM3, ENABLE);
}

/* ---------------- 中断 ---------------- */
void TIM3_IRQHandler(void)
{
    uint8_t i;
    if (TIM_GetITStatus(TIM3, TIM_IT_Update) == RESET) return;
    TIM_ClearITPendingBit(TIM3, TIM_IT_Update);

    for (i = 0; i < NAXIS; i++) {
        if (sq_hz[i]) {                       /* 自检方波模式 */
            if (++sq_cnt[i] >= sq_per[i]) {
                sq_cnt[i] = 0;
                if (sq_lvl[i]) { GPIO_ResetBits(STEP_PORT[i], STEP_PIN[i]); sq_lvl[i] = 0; }
                else           { GPIO_SetBits(STEP_PORT[i], STEP_PIN[i]);   sq_lvl[i] = 1; }
            }
            continue;
        }
        if (pulse[i]) {
            GPIO_ResetBits(STEP_PORT[i], STEP_PIN[i]);
            pulse[i] = 0;
        }
        if (f_cur[i] && todo[i] != 0) {
            acc[i] += f_cur[i];
            if (acc[i] >= TICK_HZ) {
                acc[i] -= TICK_HZ;
                GPIO_SetBits(STEP_PORT[i], STEP_PIN[i]);
                pulse[i] = 1;
                if (todo[i] > 0) { todo[i]--; pos[i]++; }
                else             { todo[i]++; pos[i]--; }
            }
        }
    }

    if (++t_ms >= TICK_PER_MS) {
        t_ms = 0;
        ms_flag = 1;
        if (tick_pend < 30) tick_pend++;
    }
}

void USART1_IRQHandler(void)
{
    uint16_t next;
    if (USART_GetITStatus(USART1, USART_IT_RXNE) != RESET) {
        uint8_t ch = (uint8_t)USART_ReceiveData(USART1);
        next = (uint16_t)((rx_head + 1) % RXBUF_SIZE);
        if (next != rx_tail) { rxbuf[rx_head] = ch; rx_head = next; }
        USART_ClearITPendingBit(USART1, USART_IT_RXNE);
    }
}

#pragma import(__use_no_semihosting)
struct __FILE { int handle; };
FILE __stdout;
void _sys_exit(int x) { x = x; }
void _ttywrch(int ch) { ch = ch; }

int fputc(int ch, FILE *f)
{
    while (USART_GetFlagStatus(USART1, USART_FLAG_TXE) == RESET);
    USART_SendData(USART1, (uint16_t)ch);
    return ch;
}

/* ---------------- 1ms 规划 ---------------- */
/* 整数平方根（用于按剩余距离限速） */
static uint32_t isqrt32(uint32_t x)
{
    uint32_t r = 0, b = 1UL << 30;
    while (b > x) b >>= 2;
    while (b) {
        if (x >= r + b) { x -= r + b; r = (r >> 1) + b; }
        else r >>= 1;
        b >>= 2;
    }
    return r;
}

static void Tick_1ms(void)
{
    uint8_t i;

    g_ms++;
    if (++svo_tk10 >= 10U) { svo_tk10 = 0; Servo_Task10ms(); }

    int32_t rem;
    uint32_t vt, vlim;
    uint64_t q;

    for (i = 0; i < NAXIS; i++) {
        /* 运行中越限保护 */
        if (i == 0 && (pos[0] > LIM_J1_STEPS || pos[0] < -LIM_J1_STEPS)) {
            todo[0] = 0; f_tgt[0] = 0; f_cur[0] = 0;
            continue;
        }
        if (i == 1 && (pos[1] > LIM_J2_STEPS || pos[1] < -LIM_J2_STEPS)) {
            todo[1] = 0; f_tgt[1] = 0; f_cur[1] = 0;
            continue;
        }
        if (i == 2 && (pos[2] > LIM_Z_MAX || pos[2] < LIM_Z_MIN)) {
            todo[2] = 0; f_tgt[2] = 0; f_cur[2] = 0;
            continue;
        }
        if (i == 3 && (pos[3] > LIM_J4_STEPS || pos[3] < -LIM_J4_STEPS)) {
            todo[3] = 0; f_tgt[3] = 0; f_cur[3] = 0;
            continue;
        }
        if (todo[i] == 0) {
            f_cur[i] = 0; f_tgt[i] = 0;
            ramp_acc[i] = 0;
            continue;
        }
        if (!enabled) { f_tgt[i] = 0; f_cur[i] = 0; continue; }

        rem = (todo[i] > 0) ? todo[i] : -todo[i];

        /* 按剩余距离限速：v <= sqrt(2*a*rem)，速度随剩余距离自然衰减 */
        vt = v_ax[i];
        q = 2ULL * (uint64_t)accel_ax[i] * (uint64_t)rem;
        if (q < 400000000ULL) {                 /* 小于 20000^2 才需要限 */
            vlim = isqrt32((uint32_t)q);
            if (vlim < vt) vt = vlim;
        }
        if (vt < MIN_FREQ) vt = MIN_FREQ;
        if (vt > MAX_FREQ) vt = MAX_FREQ;
        f_tgt[i] = vt;

        /* 带余数的加减速，保证加速度精确 */
        ramp_acc[i] += accel_ax[i];
        {
            uint32_t d = ramp_acc[i] / 1000U;
            ramp_acc[i] -= d * 1000U;
            if (d == 0) d = 1;
            if (f_cur[i] < f_tgt[i]) {
                f_cur[i] += d;
                if (f_cur[i] > f_tgt[i]) f_cur[i] = f_tgt[i];
            } else if (f_cur[i] > f_tgt[i]) {
                if (f_cur[i] > d) f_cur[i] -= d;
                else              f_cur[i] = f_tgt[i];
            }
        }
        if (f_cur[i] > MAX_FREQ) f_cur[i] = MAX_FREQ;

        /* 最后 2 步用最小频率走完，避免 1 步卡死 */
        if (rem <= 2 && f_cur[i] < CREEP_FREQ) {
            f_cur[i] = CREEP_FREQ;
            f_tgt[i] = CREEP_FREQ;
        }
    }
}

/* ---------------- 命令 ---------------- */
static void Print_Help(void)
{
    printf("\r\n=== SCARA 4-axis (J1 θ2 arm / J2 θ1 base / J3 Z lift / J4 θ3 forearm) ===\r\n");
    printf("?           help\r\n");
    printf("E <0|1>     disable / enable\r\n");
    printf("V <hz>      speed limit all (<=16000)   V1..V4 <hz> per axis\r\n");
    printf("A <hz2>     accel all (100..20000)      A1..A4 <hz2> per axis\r\n");
    printf("            default: J1/J2/J4 2000, J3 4000\r\n");
    printf("M1 <steps>  J1 θ2 relative   e.g. M1 3200\r\n");
    printf("M2 <steps>  J2 θ1 base relative (26.667 step/deg, 3:1 belt)\r\n");
    printf("M3 <steps>  J3 lift, 800 step/mm (1/8)  e.g. M3 8000 = 10mm\r\n");
    printf("M4 <steps>  J4 θ3 forearm (STEP=PA3 DIR=PB11)\r\n");
    printf("NOTE: M in motion -> ERR BUSY (wait T*=0 first)\r\n");
    printf("--- end effector servo (TIM1_CH1/PA8, 50Hz) ---\r\n");
    printf("W <us>      pulse 500..2500 (1500=stop for CR servo)\r\n");
    printf("J+ / J- / J0  jog, auto-stop 400ms after last J\r\n");
    printf("GO / GC / GH  gripper open / close / mid (ramped 3us per 10ms)\r\n");
    printf("GO<us> GC<us> set open/close pulse, e.g. GO1680 GC1350\r\n");
    printf("Q           servo status   QR  zero estimate\r\n");
    printf("K           compact: K p1 p2 p3 p4 t1 t2 t3 t4 en\r\n");
    printf("P           status: STAT P1=.. T1=.. EN=.. V=..\r\n");
    printf("X<a> <st>   set position without moving, e.g. X3 121920 (idle only)\r\n");
    printf("S           stop all (instant)\r\n");
    printf("Z           zero all (idle only)\r\n");
    printf("MS <6>      1/16 microstep (MS pin level)\r\n");
    printf("SQ<ax> <hz>  pulse test, e.g. SQ1 1000 (0=off)\r\n");
    printf("--- TMC2209 one-wire UART (idle only) ---\r\n");
    printf("TMC                 scan addr 0..3, read IFCNT\r\n");
    printf("TMCR <a> <reg>      read register, e.g. TMCR 0 2\r\n");
    printf("TMCW <a> <reg> <v>  write register (raw)\r\n");
    printf("TMCPDN <a>          GCONF.pdn_disable=1 (read-modify-write)\r\n");
    printf("TMCIHOLD <a> <ihold> <irun> <delay>   set IHOLD_IRUN\r\n");
    printf("NOTE: J1 +/-265  J2 +/-2300 (3:1)  J4 +/-265 steps; Z 0..139200\r\n");
}

static void Print_Status(void)
{
    printf("STAT P1=%ld P2=%ld P3=%ld P4=%ld T1=%ld T2=%ld T3=%ld T4=%ld EN=%d V=%lu\r\n",
           (long)pos[0], (long)pos[1], (long)pos[2], (long)pos[3],
           (long)todo[0], (long)todo[1], (long)todo[2], (long)todo[3],
           (int)enabled, (unsigned long)v_nom);
}

static int All_Idle(void)
{
    uint8_t i;
    for (i = 0; i < NAXIS; i++)
        if (todo[i] != 0) return 0;
    return 1;
}

static void Exec(char *line)
{
    char *p;
    long v;
    int ax;

    while (*line == ' ' || *line == '\t') line++;
    if (*line == '\0') return;

    switch (line[0]) {
    case '?': Print_Help(); return;

    case 'E': case 'e':
        v = strtol(line + 1, 0, 10);
        if (v) {
#if !EN_HARDWIRED
            GPIO_ResetBits(EN_PORT, EN_PIN);
#endif
            enabled = 1; printf("OK EN=1\r\n"); }
        else   {
#if !EN_HARDWIRED
                 GPIO_SetBits(EN_PORT, EN_PIN);
#endif
                 enabled = 0;
                 for (ax = 0; ax < NAXIS; ax++) { f_tgt[ax] = 0; todo[ax] = 0; }
                 printf("OK EN=0\r\n"); }
        return;

    case 'V': case 'v':
        /* V1/V2/V3/V4 单独设某轴速度；V <hz> 设全部 */
        if (line[1] >= '1' && line[1] <= '4') {
            ax = line[1] - '1';
            v  = strtol(line + 2, 0, 10);
            if (v < 1) v = 1;
            if (v > (long)MAX_FREQ) v = (long)MAX_FREQ;
            v_ax[ax] = (uint32_t)v;
            printf("OK V%d=%ld\r\n", ax + 1, v);
        } else {
            v = strtol(line + 1, 0, 10);
            if (v < 1) v = 1;
            if (v > (long)MAX_FREQ) v = (long)MAX_FREQ;
            v_nom = (uint32_t)v;
            for (ax = 0; ax < NAXIS; ax++) v_ax[ax] = v_nom;
            printf("OK V=%ld\r\n", v);
        }
        return;

    case 'A': case 'a':
        /* A1..A4 分轴加速度；A <hz2> 全部 */
        if (line[1] >= '1' && line[1] <= '4') {
            ax = line[1] - '1';
            v  = strtol(line + 2, 0, 10);
            if (v < 100) v = 100;
            if (v > 20000) v = 20000;
            accel_ax[ax] = (uint32_t)v;
            printf("OK A%d=%ld\r\n", ax + 1, v);
        } else {
            v = strtol(line + 1, 0, 10);
            if (v < 100) v = 100;
            if (v > 20000) v = 20000;
            for (ax = 0; ax < NAXIS; ax++) accel_ax[ax] = (uint32_t)v;
            printf("OK A=%ld\r\n", v);
        }
        return;

    /* ============ TMC2209 单线 UART ============ */
    case 'T': case 't':
        if (strncmp(line, "TMC", 3) != 0) { printf("ERR cmd\r\n"); return; }
#if TMC_UART_EN
        p = line + 3;
        while (*p == ' ') p++;
        if (*p == '\0' || *p == '\r') { TMC_Scan(); return; }
        if (*p == 'R') {                        /* TMCR <a> <reg> */
            int a2, r2;
            uint32_t val;
            p++;
            a2 = (int)strtol(p, &p, 10);
            r2 = (int)strtol(p, &p, 10);
            if (a2 < 0 || a2 > 3 || r2 < 0 || r2 > 0x7F) { printf("ERR TMCR\r\n"); return; }
            if (tmc_read_reg((uint8_t)a2, (uint8_t)r2, &val))
                printf("TMCR %d %02X=%08lX\r\n", a2, r2, (unsigned long)val);
            else
                printf("TMCR %d %02X no-reply\r\n", a2, r2);
            return;
        }
        if (*p == 'W') {                        /* TMCW <a> <reg> <val> */
            int a2, r2;
            unsigned long val;
            p++;
            a2  = (int)strtol(p, &p, 10);
            r2  = (int)strtol(p, &p, 10);
            val = strtoul(p, &p, 0);
            if (a2 < 0 || a2 > 3 || r2 < 0 || r2 > 0x7F) { printf("ERR TMCW\r\n"); return; }
            tmc_write_reg((uint8_t)a2, (uint8_t)r2, (uint32_t)val);
            printf("OK TMCW %d %02X=%08lX\r\n", a2, r2, (unsigned long)val);
            return;
        }
        if (strncmp(p, "PDN", 3) == 0) {        /* TMCPDN <a> */
            int a2;
            uint32_t g;
            a2 = (int)strtol(p + 3, 0, 10);
            if (a2 < 0 || a2 > 3) { printf("ERR TMCPDN\r\n"); return; }
            if (!tmc_read_reg((uint8_t)a2, 0x00U, &g)) { printf("TMCPDN %d no-reply\r\n", a2); return; }
            tmc_write_reg((uint8_t)a2, 0x00U, g | 0x40U);   /* pdn_disable */
            printf("TMCPDN %d GCONF %08lX -> %08lX\r\n", a2,
                   (unsigned long)g, (unsigned long)(g | 0x40U));
            return;
        }
        if (strncmp(p, "IHOLD", 5) == 0) {      /* TMCIHOLD <a> <ihold> <irun> <delay> */
            int a2, ih, ir, id;
            uint32_t val;
            p += 5;
            a2 = (int)strtol(p, &p, 10);
            ih = (int)strtol(p, &p, 10);
            ir = (int)strtol(p, &p, 10);
            id = (int)strtol(p, &p, 10);
            if (a2 < 0 || a2 > 3) { printf("ERR TMCIHOLD\r\n"); return; }
            if (ih < 0) ih = 0; if (ih > 31) ih = 31;
            if (ir < 0) ir = 0; if (ir > 31) ir = 31;
            if (id < 0) id = 0; if (id > 15) id = 15;
            val = ((uint32_t)id << 16) | ((uint32_t)ir << 8) | (uint32_t)ih;
            tmc_write_reg((uint8_t)a2, 0x10U, val);
            printf("OK TMCIHOLD %d=%06lX\r\n", a2, (unsigned long)val);
            return;
        }
        printf("ERR TMC subcmd\r\n");
        return;
#else
        printf("ERR TMC disabled\r\n");
        return;
#endif

    /* ============ 舵机（末端执行器）命令 ============ */
    case 'W': case 'w':          /* W <us> 直接输出脉宽 */
        v = strtol(line + 1, 0, 10);
        if (v < 500 || v > 2500) { printf("ERR W500..W2500\r\n"); return; }
        svo_dir = 0;             /* 取消点动，避免 keepalive 回中位 */
        svo_dst = (uint16_t)v;
        Servo_SetPulse((uint16_t)v);
        Servo_Enable();
        printf("OK W=%ld us\r\n", v);
        return;

    case 'J': case 'j':          /* J+ / J- / J0 点动（死守 400ms） */
        if (line[1] == '+')      svo_dir = 1;
        else if (line[1] == '-') svo_dir = -1;
        else                     svo_dir = 0;
        svo_lastjog = g_ms;
        if (svo_busy) { svo_busy = 0; svo_mdir = 0; }
        Servo_WriteDir();
        printf("OK J=%d\r\n", (int)svo_dir);
        return;

    case 'G': case 'g':          /* 夹爪：GO 展开 / GC 收起 / GH 中位 */
        {
            v = strtol(line + 2, 0, 10);
            svo_dir = 0;         /* 取消点动，渐变按新目标执行 */
            if (line[1] == 'O' || line[1] == 'o') {
                if (v >= 500 && v <= 2500) svo_open = (uint16_t)v;
                svo_dst = svo_open;
                printf("OK GO dst=%u us (open)\r\n", (unsigned)svo_open);
            } else if (line[1] == 'C' || line[1] == 'c') {
                if (v >= 500 && v <= 2500) svo_close = (uint16_t)v;
                svo_dst = svo_close;
                printf("OK GC dst=%u us (close)\r\n", (unsigned)svo_close);
            } else if (line[1] == 'H' || line[1] == 'h') {
                svo_dst = SVO_NEUTRAL_US;
                printf("OK GH dst=%u us (mid)\r\n", (unsigned)SVO_NEUTRAL_US);
            } else {
                printf("ERR GO/GC/GH, e.g. GO  GO1680  GC1350\r\n");
            }
        }
        return;

    case 'Q': case 'q':          /* Q 查询 / QR 估计角度归零 */
        if (line[1] == 'R' || line[1] == 'r') {
            svo_busy = 0; svo_mdir = 0; svo_dir = 0;
            svo_pos = 0.0f; svo_tgt = 0.0f;
            Servo_SetPulse(SVO_NEUTRAL_US); Servo_Enable();
            printf("OK QR pos=0\r\n");
        } else if (line[1] == 'F' || line[1] == 'f') {
            Servo_Disable();
            printf("OK QF servo off\r\n");
        } else {
            printf("SVO pos=%.0f busy=%d dir=%d en=%d\r\n",
                   (double)svo_pos, (int)svo_busy, (int)svo_dir, (int)svo_en);
        }
        return;

    case 'S': case 's':
        if ((line[1] == 'Q' || line[1] == 'q')) {
            /* SQ<axis> <hz>  自检方波 */
            ax = (int)strtol(line + 2, &p, 10);
            v  = strtol(p, 0, 10);
            if (ax < 1 || ax > NAXIS) { printf("ERR axis\r\n"); return; }
            if (!All_Idle()) { printf("ERR BUSY\r\n"); return; }
            ax -= 1;
            if (v <= 0) {
                sq_hz[ax] = 0;
                GPIO_ResetBits(STEP_PORT[ax], STEP_PIN[ax]);
                printf("OK SQ%d off\r\n", ax + 1);
            } else {
                if (v > 5000) v = 5000;
                sq_hz[ax]  = (uint32_t)v;
                sq_per[ax] = TICK_HZ / (2U * (uint32_t)v);
                if (sq_per[ax] == 0) sq_per[ax] = 1;
                sq_cnt[ax] = 0;
                sq_lvl[ax] = 0;
                printf("OK SQ%d=%ld\r\n", ax + 1, v);
            }
            return;
        }
        for (ax = 0; ax < NAXIS; ax++) { f_tgt[ax] = 0; todo[ax] = 0; f_cur[ax] = 0; sq_hz[ax] = 0; }
        printf("OK stop\r\n");
        return;

    case 'P': case 'p': Print_Status(); return;

    case 'K': case 'k':          /* 紧凑状态：K p1..p4 t1..t4 en（约 40 字符） */
        printf("K %ld %ld %ld %ld %ld %ld %ld %ld %d\r\n",
               (long)pos[0], (long)pos[1], (long)pos[2], (long)pos[3],
               (long)todo[0], (long)todo[1], (long)todo[2], (long)todo[3],
               (int)enabled);
        return;

    case 'Z': case 'z':
        if (!All_Idle()) { printf("ERR BUSY\r\n"); return; }
        for (ax = 0; ax < NAXIS; ax++) pos[ax] = 0;
        printf("OK Z\r\n");
        return;

    case 'X': case 'x':          /* X<轴> <步数>：直接设定位置计数，不产生运动 */
        ax = (int)strtol(line + 1, &p, 10);
        v  = strtol(p, 0, 10);
        if (ax < 1 || ax > NAXIS) { printf("ERR X<axis> <steps>\r\n"); return; }
        if (!All_Idle()) { printf("ERR BUSY\r\n"); return; }
        pos[ax - 1] = (int32_t)v;
        todo[ax - 1] = 0; f_tgt[ax - 1] = 0; f_cur[ax - 1] = 0;
        printf("OK X%d=%ld\r\n", ax, v);
        return;

    case 'M': case 'm':
        if (line[1] == 'S' || line[1] == 's') {         /* MS <n> */
            v = strtol(line + 2, 0, 10);
            if (v == 6) { GPIO_SetBits(MS1_PORT, MS1_PIN); GPIO_SetBits(MS2_PORT, MS2_PIN); }
            else        { GPIO_ResetBits(MS1_PORT, MS1_PIN); GPIO_ResetBits(MS2_PORT, MS2_PIN); }
            printf("OK MS\r\n");
            return;
        }
        ax = (int)strtol(line + 1, &p, 10);
        v  = strtol(p, 0, 10);
        if (ax < 1 || ax > NAXIS) { printf("ERR axis\r\n"); return; }

        if (v == 0) { printf("ERR steps=0\r\n"); return; }
        if (!enabled) { printf("ERR DISABLED\r\n"); return; }
        ax -= 1;
        if (todo[ax] != 0) {                            /* 运行中不覆盖 */
            printf("ERR BUSY%d\r\n", ax + 1);
            return;
        }
        /* 硬限位检查（相对零点） */
        if (ax == 0) {
            long np = (long)pos[0] + v;
            if (np > LIM_J1_STEPS || np < -LIM_J1_STEPS) {
                printf("ERR J1 limit +/-%ld steps (now %ld)\r\n",
                       (long)LIM_J1_STEPS, (long)pos[0]);
                return;
            }
        }
        if (ax == 1) {
            long np = (long)pos[1] + v;
            if (np > LIM_J2_STEPS || np < -LIM_J2_STEPS) {
                printf("ERR J2 limit +/-%ld steps (now %ld)\r\n",
                       (long)LIM_J2_STEPS, (long)pos[1]);
                return;
            }
        }
        if (ax == 2) {
            long np = (long)pos[2] + v;
            if (np > LIM_Z_MAX || np < LIM_Z_MIN) {
                printf("ERR Z limit %ld..%ld steps (now %ld)\r\n",
                       (long)LIM_Z_MIN, (long)LIM_Z_MAX, (long)pos[2]);
                return;
            }
        }
        if (ax == 3) {
            long np = (long)pos[3] + v;
            if (np > LIM_J4_STEPS || np < -LIM_J4_STEPS) {
                printf("ERR J4 limit +/-%ld steps (now %ld)\r\n",
                       (long)LIM_J4_STEPS, (long)pos[3]);
                return;
            }
        }
        /* DIR 与 todo 原子更新：防止 ISR 在换向中途取到旧方向 */
        {
            uint32_t primask = __get_PRIMASK();
            uint8_t hi = (v > 0) ? 1 : 0;
            __disable_irq();
            if (DIR_INV[ax]) hi = !hi;
            if (hi) GPIO_SetBits(DIR_PORT[ax], DIR_PIN[ax]);
            else    GPIO_ResetBits(DIR_PORT[ax], DIR_PIN[ax]);
            todo[ax]  = (int32_t)v;
            acc[ax]   = 0;
            f_tgt[ax] = v_ax[ax];
            __set_PRIMASK(primask);
        }
        printf("OK M%d %ld\r\n", ax + 1, v);
        return;

    default: printf("ERR cmd\r\n"); return;
    }
}

static void Poll_UART(void)
{
    static char line[64];
    static uint8_t n = 0;
    char ch;
    while (rx_tail != rx_head) {
        ch = (char)rxbuf[rx_tail];
        rx_tail = (uint16_t)((rx_tail + 1) % RXBUF_SIZE);
        if (ch == '\r' || ch == '\n') {
            line[n] = '\0';
            if (n) Exec(line);
            n = 0;
        } else if (ch >= 0x20 && ch <= 0x7E) {
            if (n < sizeof(line) - 1) line[n++] = ch;
        }
    }
}

int main(void)
{
    uint8_t i;
    uint32_t led = 0;

    Pins_Safe_Init();          /* 第一步：STEP/DIR 钉在低电平，防悬空拾噪 */
    GPIO_Init_All();
    USART1_Init(115200);
    Servo_PWM_Init();          /* 舵机 PWM 准备好但不启动 */
    TIM3_Init();
#if TMC_UART_EN
    TMC_TimeInit();
#endif

    for (i = 0; i < NAXIS; i++) {
        pos[i] = 0; acc[i] = 0; f_cur[i] = 0; f_tgt[i] = 0;
        todo[i] = 0; pulse[i] = 0;
    }

    /* 复位原因诊断：区分掉电/外部复位/看门狗/软件复位 */
    {
        uint32_t csr = RCC->CSR;
        enabled = 1;      /* EN 由急停硬件接地，驱动器恒使能 */
        printf("\r\n[RST] POR=%d PIN=%d SW=%d IWDG=%d WWDG=%d LPWR=%d\r\n",
               (csr & RCC_CSR_PORRSTF) ? 1 : 0,
               (csr & RCC_CSR_PINRSTF) ? 1 : 0,
               (csr & RCC_CSR_SFTRSTF) ? 1 : 0,
               (csr & RCC_CSR_IWDGRSTF) ? 1 : 0,
               (csr & RCC_CSR_WWDGRSTF) ? 1 : 0,
               (csr & RCC_CSR_LPWRRSTF) ? 1 : 0);
        RCC->CSR |= RCC_CSR_RMVF;      /* 清标志，下次重新记录 */
    }
    printf("SCARA 4-axis ready, SYSCLK=%u Hz\r\n", (unsigned)SystemCoreClock);
    Print_Help();

    while (1) {
        Poll_UART();
        if (tick_pend) {
            while (tick_pend) { tick_pend--; Tick_1ms(); }
            ms_flag = 0;
            if (++led >= 500) {
                led = 0;
                GPIO_WriteBit(GPIOC, GPIO_Pin_13,
                              (BitAction)(1 - GPIO_ReadOutputDataBit(GPIOC, GPIO_Pin_13)));
            }
        }
    }
}
