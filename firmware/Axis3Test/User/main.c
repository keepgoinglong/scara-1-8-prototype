/**
 * @file    main.c
 * @brief   三轴（SCARA 3T）步进控制固件  STM32F103C8T6
 *
 * 轴定义
 *   J1  臂1旋转  STEP=PA0  DIR=PB0
 *   J2  臂2旋转  STEP=PA1  DIR=PB1
 *   J3  升降丝杆 STEP=PA2  DIR=PB10   (T8×2 导程 2mm → 1600 步/mm @1/16)
 *   公共 EN=PB13（低有效）  MS1=PB6 MS2=PB7（高=1/16）
 *   UART1 PA9/PA10 115200
 *
 * 指令
 *   E <0|1>          失能/使能
 *   V <步/s>         全局速度上限
 *   A <步/s^2>       全局加速度
 *   M<轴> <步数>     相对定位  M1 3200 / M2 -1600 / M3 16000
 *   G <x> <y> <z>    直角坐标移动（内部反解，单位 mm）★由上位机算，这里不用
 *   S                全部停止
 *   P                状态：STAT P1=.. P2=.. P3=.. T1=.. T2=.. T3=.. EN=.. V=..
 *   Z                三轴位置清零
 *   MS <n>           细分（TMC 用 MS 6 = 1/16）
 */
#include "stm32f10x.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NAXIS           4
#define TICK_HZ         100000U
#define TICK_PER_MS     (TICK_HZ / 1000U)
#define MAX_FREQ        40000U
#define MIN_FREQ        10U
#define CREEP_FREQ      50U

/* ================= 实测标定宏（上机核对后只改这里）=================
   核对方法：M2 4800 应转 120°（40 步/° × 120），M3 8000 应升 2.5 mm（3200 步/mm）
   底座 J2：2026-12-05 上机实测 40 步/°（14400 步/圈；等效两级 3:1 × 1/8 细分）
   大臂 J1 / 腕部 J4：1/2 细分 = 400 步/圈 = 1.111 步/°
   Z 升降 J3：T8×2 导程 2mm，1/32 = 6400 步/圈 = 3200 步/mm */
#define J2_STEPS_PER_DEG_MILLI  40000L   /* 40 步/°（毫步/度，2026-12-05 实测校正） */
#define J1_STEPS_PER_DEG_MILLI  1111L    /* 1.111 步/° */
#define J4_STEPS_PER_DEG_MILLI  1111L    /* 1.111 步/° */
#define Z_STEPS_PER_MM          3200L    /* 3200 步/mm */
#define Z_TRAVEL_MM             170L     /* 有效行程裕量 170 mm（物理 184 mm） */

#define STEPS_FROM_MDEG(md, deg) (((md) * (deg) + 500L) / 1000L)

/* ===== 各轴硬/软限位（由标定宏推导：±120°；Z 行程 0..170mm）===== */
#define LIM_J1_STEPS    STEPS_FROM_MDEG(J1_STEPS_PER_DEG_MILLI, 120L)  /* 133  */
#define LIM_J4_STEPS    STEPS_FROM_MDEG(J4_STEPS_PER_DEG_MILLI, 120L)  /* 133  */
#define LIM_J2_STEPS    STEPS_FROM_MDEG(J2_STEPS_PER_DEG_MILLI, 120L)  /* 4800 */
#define LIM_Z_TRAVEL    (Z_TRAVEL_MM * Z_STEPS_PER_MM)                 /* 544000 */
/* Z 限位开关安装位置：0=底部（回零后 pos=0，向上为正，兼容旧面板）
   1=顶部（回零后 pos=0，向下为负；须同时在面板/上位机翻转 Z 约定） */
#define HOME_Z_SWITCH_TOP  0
#if HOME_Z_SWITCH_TOP
  #define LIM_Z_MIN   (-LIM_Z_TRAVEL)
  #define LIM_Z_MAX   0L
#else
  #define LIM_Z_MIN   0L
  #define LIM_Z_MAX   (LIM_Z_TRAVEL)
#endif

/* ================= 限位开关（机械微动，3 线 V/G/S 模块）=================
   PA4=Z、PA5=底座 J2、PA6=大臂 J1（第 3 个开关可选）
   内部上拉；开关另一端接 GND，触发时读到低电平。
   断 24 V 后可发 LS 手动按压验证通断。 */
#define LS_PORT          GPIOA
#define LS_Z_PIN         GPIO_Pin_4
#define LS_J2_PIN        GPIO_Pin_5
#define LS_J1_PIN        GPIO_Pin_6
#define LS_J1_ENABLED    1        /* 1 = 接入第 3 个开关（PA6）后启用（2026-12-05 起 J1 回零启用） */
#define LS_ACTIVE_LOW    1        /* 1 = 触发为低电平（开关对地）；0 = 常闭/高电平触发 */

static uint8_t LS_Raw(uint16_t pin)
{
    return (GPIO_ReadInputDataBit(LS_PORT, pin) == Bit_SET) ? 1 : 0;
}
static uint8_t LS_Trig(uint16_t pin)
{
#if LS_ACTIVE_LOW
    return (uint8_t)!LS_Raw(pin);
#else
    return LS_Raw(pin);
#endif
}
static uint8_t LS_Z(void)  { return LS_Trig(LS_Z_PIN); }
static uint8_t LS_J2(void) { return LS_Trig(LS_J2_PIN); }
static uint8_t LS_J1(void) { return LS_J1_ENABLED ? LS_Trig(LS_J1_PIN) : 0; }

/* ================= 自动回零（H）参数 ================= */
#define HOME_Z_DIR           (-1)    /* Z 找零方向：-1=向下（开关在底部）；+1=向上（配 HOME_Z_SWITCH_TOP=1） */
#define HOME_J2_DIR          (-1)    /* J2 找零方向：-1=转向开关安装侧（单侧极限，如 -85°）；装反改 +1 */
#define HOME_J1_DIR          (-1)    /* J1 找零方向：-1=转向肘部开关侧（单侧极限，如 -110°）；装反改 +1 */
#define HOME_Z_COARSE_HZ     16000U  /* Z 粗找 ≈5 mm/s */
#define HOME_Z_FINE_HZ       1600U   /* Z 精找 0.5 mm/s */
#define HOME_J2_COARSE_HZ    600U    /* J2 粗找 15 °/s（600 步/s ÷ 40 步/°） */
#define HOME_J2_FINE_HZ      180U    /* J2 精找 4.5 °/s（180 步/s ÷ 40 步/°） */
#define HOME_J1_COARSE_HZ    17U     /* J1 粗找 ≈15 °/s（17 步/s ÷ 1.111；装反会背离开关） */
#define HOME_J1_FINE_HZ      10U     /* J1 精找 ≈9 °/s（5 步/s 低于 MIN_FREQ 10，取 10） */
#define HOME_Z_BACKOFF_MM    5L
#define HOME_Z_LIFT_MM       100L    /* Z 回零后抬升安全高度 */
#define HOME_J2_BACKOFF_DEG  5L
#define HOME_J1_BACKOFF_DEG  5L
/* ---- 旋转轴极限位偏置（开关装在单侧行程极限，而非几何 0°）----
   精找触发处即为该极限角：先把 pos 置为偏置步数，再自动走回几何 0°。
   若开关改装在 +85°/+110° 一侧，把 OFFSET_DEG 改成正值即可（回程方向自动翻转）。 */
#define HOME_J2_OFFSET_DEG   (-85L)  /* J2 开关触发处相对几何 0°（单侧极限） */
#define HOME_J1_OFFSET_DEG   (-110L) /* J1 开关触发处相对几何 0°（单侧极限） */
#define STEPS_SIGNED(md, deg) \
    (((deg) >= 0) ? STEPS_FROM_MDEG((md), (deg)) : -STEPS_FROM_MDEG((md), -(deg)))
#define HOME_J2_OFFSET_STEPS STEPS_SIGNED(J2_STEPS_PER_DEG_MILLI, HOME_J2_OFFSET_DEG)
#define HOME_J1_OFFSET_STEPS STEPS_SIGNED(J1_STEPS_PER_DEG_MILLI, HOME_J1_OFFSET_DEG)
#define HOME_J1_RETURN_DEG   0L      /* J1 回零后停靠角：0°=几何零位；想直接停在折臂扫描位可取 -105 */
#define HOME_SEEK_TMO_MS     90000UL /* 粗找阶段超时 */
#define HOME_MOVE_TMO_MS     30000UL /* 回退/抬升阶段超时 */
#define HOME_ACCEL_HZ2       20000UL /* 回零期间临时加速度（≤上限 20000） */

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

/* ---------------- 回零（H）状态机 ---------------- */
enum {
    HS_IDLE = 0,
    HS_Z_COARSE, HS_Z_BACKOFF, HS_Z_FINE, HS_Z_LIFT,
    HS_J2_COARSE, HS_J2_BACKOFF, HS_J2_FINE, HS_J2_RETURN,
    HS_J1_COARSE, HS_J1_BACKOFF, HS_J1_FINE, HS_J1_RETURN
};
static volatile uint8_t  home_st    = HS_IDLE;
static volatile uint8_t  home_ax    = 0xFF;  /* 1ms 中断内检测限位的轴号，0xFF=无 */
static volatile uint8_t  home_hit   = 0;     /* 中断置位：开关已触发 */
static volatile uint8_t  home_abort = 0;     /* S 急停置位 */
static volatile uint8_t  home_relax = 0;     /* 找零期间放宽软限位的轴位掩码 */
static uint32_t          home_t0    = 0;     /* 当前阶段起始时刻 */
static uint32_t          home_save_v[NAXIS];
static uint32_t          home_save_a[NAXIS];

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
static const uint8_t DIR_INV[NAXIS] = {0, 0, 1, 0};   /* 每轴速度 */
static volatile uint32_t accel_hz2     = 2000;   /* 全局默认（历史 A=5000 已致掉电复位，默认保持 2000） */
static volatile uint32_t accel_ax[NAXIS] = {2000, 2000, 2000, 2000};  /* 各轴独立 */
static volatile uint8_t  enabled   = 0;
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

static void Servo_WriteDir(void)
{
    float us = (float)SVO_NEUTRAL_US + (float)svo_dir * (float)svo_speed * SVO_US_PER_UNIT;
    Servo_SetPulse(svo_clamp(us));
    Servo_Enable();
}

/* 每 10ms 调用 */
static void Servo_Task10ms(void)
{
    /* 夹爪脉宽平滑渐变：每 10ms 走 3us */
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

    /* 四轴全部下拉，避免烧录/复位瞬间拾噪（含 J4：PA3 / PB11） */
    g.GPIO_Pin   = STEP_PIN[0] | STEP_PIN[1] | STEP_PIN[2] | STEP_PIN[3];
    g.GPIO_Mode  = GPIO_Mode_IPD;
    g.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_Init(GPIOA, &g);

    g.GPIO_Pin   = DIR_PIN[0] | DIR_PIN[1] | DIR_PIN[2] | DIR_PIN[3];
    g.GPIO_Mode  = GPIO_Mode_IPD;
    GPIO_Init(GPIOB, &g);
}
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

    /* MS1/MS2 = 高 → TMC2209 1/16（必须显式设为输出，否则继承上面的浮空模式） */
    g.GPIO_Mode = GPIO_Mode_Out_PP;
    g.GPIO_Pin  = MS1_PIN | MS2_PIN;
    GPIO_Init(GPIOB, &g);
    GPIO_SetBits(GPIOB, MS1_PIN | MS2_PIN);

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

    /* 限位开关输入：PA4(Z)/PA5(J2)/PA6(J1 预留)，内部上拉，开关对地 */
    g.GPIO_Pin   = LS_Z_PIN | LS_J2_PIN | LS_J1_PIN;
    g.GPIO_Mode  = GPIO_Mode_IPU;
    g.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_Init(GPIOA, &g);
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

    /* 回零找零：限位开关触发即停（在 1ms 节拍内响应，不等走完 todo） */
    if (home_ax != 0xFF) {
        uint8_t hit = 0;
        if (home_ax == 0)      hit = LS_J1();
        else if (home_ax == 1) hit = LS_J2();
        else if (home_ax == 2) hit = LS_Z();
        if (hit) {
            todo[home_ax]  = 0;
            f_cur[home_ax] = 0;
            f_tgt[home_ax] = 0;
            home_hit = 1;
        }
    }

    if (++svo_tk10 >= 10U) { svo_tk10 = 0; Servo_Task10ms(); }
    int32_t rem;
    uint32_t vt, vlim;
    uint64_t q;

    for (i = 0; i < NAXIS; i++) {
        /* 运行中越限保护：只在"继续朝越界方向"时刹车；
           已停在限位上时反方向指令必须放行，否则会永久锁死 */
        {
            long hi2 = 0, lo2 = 0;
            uint8_t check = 1;
            if (i == 0) { hi2 = LIM_J1_STEPS;  lo2 = -LIM_J1_STEPS; }
            if (i == 1) { hi2 = LIM_J2_STEPS;  lo2 = -LIM_J2_STEPS; }
            if (i == 2) { hi2 = LIM_Z_MAX;     lo2 = LIM_Z_MIN; }
            if (i == 3) { hi2 = LIM_J4_STEPS;  lo2 = -LIM_J4_STEPS; }
            if (home_relax & (uint8_t)(1u << i)) check = 0;   /* 找零轴放宽软限位，靠开关+超时兜底 */
            if (check && pos[i] >= hi2 && todo[i] > 0) {
                todo[i] = 0; f_tgt[i] = 0; f_cur[i] = 0;
                continue;
            }
            if (check && pos[i] <= lo2 && todo[i] < 0) {
                todo[i] = 0; f_tgt[i] = 0; f_cur[i] = 0;
                continue;
            }
        }
        if (todo[i] == 0) {
            f_cur[i] = 0; f_tgt[i] = 0;
            ramp_acc[i] = 0;
            continue;
        }
        /* 注意：不做软件使能判断。EN 由急停硬件接地，软件门禁只会造成"莫名不动" */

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
                else f_cur[i] = f_tgt[i];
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
/* ---------------- 两段式自动回零（H）：先 Z 后 J2 ---------------- */
static void Home_SaveCal(void)
{
    uint8_t i;
    for (i = 0; i < NAXIS; i++) { home_save_v[i] = v_ax[i]; home_save_a[i] = accel_ax[i]; }
}

static void Home_RestoreCal(void)
{
    uint8_t i;
    for (i = 0; i < NAXIS; i++) { v_ax[i] = home_save_v[i]; accel_ax[i] = home_save_a[i]; }
}

/* 回零专用移动：原子设置 DIR + todo，临时速度/加速度（完成后 Home_RestoreCal 还原） */
static void Home_Move(uint8_t ax, int8_t dir, int32_t steps, uint32_t hz)
{
    uint8_t hi = (dir > 0) ? 1 : 0;
    if (steps < 0) steps = -steps;
    if (DIR_INV[ax]) hi = (uint8_t)!hi;
    __disable_irq();
    if (hi) GPIO_SetBits(DIR_PORT[ax], DIR_PIN[ax]);
    else    GPIO_ResetBits(DIR_PORT[ax], DIR_PIN[ax]);
    v_ax[ax]      = hz;
    accel_ax[ax]  = HOME_ACCEL_HZ2;
    acc[ax]       = 0;
    ramp_acc[ax]  = 0;
    f_tgt[ax]     = hz;
    todo[ax]      = (dir > 0) ? steps : -steps;
    __enable_irq();
}

static void Home_Begin(void)
{
    uint8_t i;
    for (i = 0; i < NAXIS; i++) {
        if (todo[i] != 0) { printf("ERR BUSY HOME (axis moving)\r\n"); return; }
    }
    if (home_st != HS_IDLE) { printf("ERR HOME BUSY\r\n"); return; }

    Home_SaveCal();
    home_abort = 0;
    home_hit   = 0;
    home_relax = (uint8_t)((1u << 2) | (1u << 1));   /* Z、J2 找零期间放宽软限位 */
    home_t0    = g_ms;
    home_ax    = 2;
    /* 粗找 Z：向限位方向最多走满行程 + 余量 */
    Home_Move(2, (int8_t)HOME_Z_DIR,
              (int32_t)(LIM_Z_TRAVEL + HOME_Z_BACKOFF_MM * Z_STEPS_PER_MM),
              HOME_Z_COARSE_HZ);
    home_st = HS_Z_COARSE;
    printf("OK HOME START (Z coarse -> fine -> lift, then J2 -> 0, then J1 -> %ld)\r\n",
           (long)HOME_J1_RETURN_DEG);
}

/* 主循环每圈调用；S 急停置 home_abort，本函数负责收尾 */
static void Home_Task(void)
{
    if (home_st == HS_IDLE) return;

    if (home_abort) {
        uint8_t i;
        __disable_irq();
        for (i = 0; i < NAXIS; i++) { todo[i] = 0; f_tgt[i] = 0; f_cur[i] = 0; }
        __enable_irq();
        Home_RestoreCal();
        home_relax = 0;
        home_ax    = 0xFF;
        home_hit   = 0;
        home_abort = 0;
        home_st    = HS_IDLE;
        printf("ERR HOME ABORTED\r\n");
        return;
    }

    switch (home_st) {
    case HS_Z_COARSE:
        if (home_hit) {
            home_hit = 0;
            home_ax  = 0xFF;
            Home_Move(2, (int8_t)-HOME_Z_DIR, HOME_Z_BACKOFF_MM * Z_STEPS_PER_MM, HOME_Z_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_Z_BACKOFF;
            printf("... Z coarse hit, backoff %ld mm\r\n", (long)HOME_Z_BACKOFF_MM);
        } else if ((g_ms - home_t0) > HOME_SEEK_TMO_MS) {
            printf("ERR HOME Z seek timeout (PA4 限位接线?)\r\n");
            goto home_fail;
        }
        break;

    case HS_Z_BACKOFF:
        if (todo[2] == 0) {
            home_ax = 2;
            Home_Move(2, (int8_t)HOME_Z_DIR,
                      HOME_Z_BACKOFF_MM * 2L * Z_STEPS_PER_MM, HOME_Z_FINE_HZ);
            home_t0 = g_ms;
            home_st = HS_Z_FINE;
            printf("... Z fine seek\r\n");
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME Z backoff timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_Z_FINE:
        if (home_hit) {
            home_hit = 0;
            home_ax  = 0xFF;
            pos[2]   = 0;                     /* 精找触发处 = Z 零点 */
            Home_Move(2, (int8_t)-HOME_Z_DIR, HOME_Z_LIFT_MM * Z_STEPS_PER_MM, HOME_Z_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_Z_LIFT;
            printf("... Z zeroed, lift %ld mm to safe height\r\n", (long)HOME_Z_LIFT_MM);
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME Z fine timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_Z_LIFT:
        if (todo[2] == 0) {
            home_relax &= (uint8_t)~(1u << 2);   /* Z 恢复正常软限位 */
            home_ax = 1;
            Home_Move(1, (int8_t)HOME_J2_DIR,
                      (int32_t)(3L * LIM_J2_STEPS), HOME_J2_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_J2_COARSE;
            printf("... J2 coarse seek\r\n");
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME Z lift timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_J2_COARSE:
        if (home_hit) {
            home_hit = 0;
            home_ax  = 0xFF;
            Home_Move(1, (int8_t)-HOME_J2_DIR,
                      STEPS_FROM_MDEG(J2_STEPS_PER_DEG_MILLI, HOME_J2_BACKOFF_DEG),
                      HOME_J2_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_J2_BACKOFF;
            printf("... J2 coarse hit, backoff %ld deg\r\n", (long)HOME_J2_BACKOFF_DEG);
        } else if ((g_ms - home_t0) > HOME_SEEK_TMO_MS) {
            printf("ERR HOME J2 seek timeout (PA5 限位接线?)\r\n");
            goto home_fail;
        }
        break;

    case HS_J2_BACKOFF:
        if (todo[1] == 0) {
            home_ax = 1;
            Home_Move(1, (int8_t)HOME_J2_DIR,
                      STEPS_FROM_MDEG(J2_STEPS_PER_DEG_MILLI, HOME_J2_BACKOFF_DEG * 2L),
                      HOME_J2_FINE_HZ);
            home_t0 = g_ms;
            home_st = HS_J2_FINE;
            printf("... J2 fine seek\r\n");
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME J2 backoff timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_J2_FINE:
        if (home_hit) {
            long ret;
            home_hit   = 0;
            home_ax    = 0xFF;
            pos[1]     = (int32_t)HOME_J2_OFFSET_STEPS;   /* 开关触发处 = 单侧极限角 */
            /* 从偏置位置走回几何 0°（方向随 OFFSET 正负自动翻转） */
            ret = -(long)HOME_J2_OFFSET_STEPS;
            Home_Move(1, (ret > 0) ? 1 : -1, (int32_t)((ret > 0) ? ret : -ret),
                      HOME_J2_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_J2_RETURN;
            printf("... J2 zeroed @%ld deg, return to 0 deg\r\n", (long)HOME_J2_OFFSET_DEG);
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME J2 fine timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_J2_RETURN:
        if (todo[1] == 0) {
            home_relax &= (uint8_t)~(1u << 1);   /* J2 恢复正常软限位 */
            home_relax |= (uint8_t)(1u << 0);    /* J1 找零期间放宽软限位 */
            home_ax = 0;
            Home_Move(0, (int8_t)HOME_J1_DIR,
                      (int32_t)(3L * LIM_J1_STEPS), HOME_J1_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_J1_COARSE;
            printf("... J1 coarse seek\r\n");
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME J2 return timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_J1_COARSE:
        if (home_hit) {
            home_hit = 0;
            home_ax  = 0xFF;
            Home_Move(0, (int8_t)-HOME_J1_DIR,
                      STEPS_FROM_MDEG(J1_STEPS_PER_DEG_MILLI, HOME_J1_BACKOFF_DEG),
                      HOME_J1_COARSE_HZ);
            home_t0 = g_ms;
            home_st = HS_J1_BACKOFF;
            printf("... J1 coarse hit, backoff %ld deg\r\n", (long)HOME_J1_BACKOFF_DEG);
        } else if ((g_ms - home_t0) > HOME_SEEK_TMO_MS) {
            printf("ERR HOME J1 seek timeout (PA6 限位接线?)\r\n");
            goto home_fail;
        }
        break;

    case HS_J1_BACKOFF:
        if (todo[0] == 0) {
            home_ax = 0;
            Home_Move(0, (int8_t)HOME_J1_DIR,
                      STEPS_FROM_MDEG(J1_STEPS_PER_DEG_MILLI, HOME_J1_BACKOFF_DEG * 2L),
                      HOME_J1_FINE_HZ);
            home_t0 = g_ms;
            home_st = HS_J1_FINE;
            printf("... J1 fine seek\r\n");
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME J1 backoff timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_J1_FINE:
        if (home_hit) {
            long ret;
            home_hit   = 0;
            home_ax    = 0xFF;
            pos[0]     = (int32_t)HOME_J1_OFFSET_STEPS;   /* 开关触发处 = 单侧极限角 */
            ret = STEPS_SIGNED(J1_STEPS_PER_DEG_MILLI, HOME_J1_RETURN_DEG)
                  - (long)HOME_J1_OFFSET_STEPS;
            if (ret == 0) {
                home_relax = 0;
                Home_RestoreCal();
                home_st = HS_IDLE;
                printf("OK HOME (Z=0 lifted %ld mm, J2=0, J1@%ld)\r\n",
                       (long)HOME_Z_LIFT_MM, (long)HOME_J1_OFFSET_DEG);
            } else {
                Home_Move(0, (ret > 0) ? 1 : -1, (int32_t)((ret > 0) ? ret : -ret),
                          HOME_J1_COARSE_HZ);
                home_t0 = g_ms;
                home_st = HS_J1_RETURN;
                printf("... J1 zeroed @%ld deg, return to %ld deg\r\n",
                       (long)HOME_J1_OFFSET_DEG, (long)HOME_J1_RETURN_DEG);
            }
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME J1 fine timeout\r\n");
            goto home_fail;
        }
        break;

    case HS_J1_RETURN:
        if (todo[0] == 0) {
            home_relax = 0;
            Home_RestoreCal();
            home_st = HS_IDLE;
            printf("OK HOME (Z=0 lifted %ld mm, J2=0, J1=%ld)\r\n",
                   (long)HOME_Z_LIFT_MM, (long)HOME_J1_RETURN_DEG);
        } else if ((g_ms - home_t0) > HOME_MOVE_TMO_MS) {
            printf("ERR HOME J1 return timeout\r\n");
            goto home_fail;
        }
        break;

    default:
        home_st = HS_IDLE;
        break;
    }
    return;

home_fail:
    {
        uint8_t i;
        __disable_irq();
        for (i = 0; i < NAXIS; i++) { todo[i] = 0; f_tgt[i] = 0; f_cur[i] = 0; }
        __enable_irq();
    }
    Home_RestoreCal();
    home_relax = 0;
    home_ax    = 0xFF;
    home_hit   = 0;
    home_st    = HS_IDLE;
    printf("ERR HOME FAILED\r\n");
}

/* ---------------- 命令 ---------------- */
static void Print_Help(void)
{
    printf("\r\n=== SCARA 3-axis (J1/J2 rot, J3 lift) ===\r\n");
    printf("?           help\r\n");
    printf("E <0|1>     disable / enable\r\n");
    printf("V <hz>      speed limit (1..40000)\r\n");
    printf("A <hz2>     accel (100..20000, default 2000)\r\n");
    printf("M1 <steps>  J1 relative   e.g. M1 3200\r\n");
    printf("M2 <steps>  J2 relative, 40 step/deg  e.g. M2 4800 = 120deg\r\n");
    printf("M3 <steps>  J3 lift, 3200 step/mm (1/32)  e.g. M3 8000 = 2.5mm\r\n");
    printf("M4 <steps>  J4 wrist/forearm (STEP=PA3 DIR=PB11)\r\n");
    printf("H           homing: Z -> lift, J2 -> offset(%lddeg) -> 0, J1 -> offset(%lddeg) -> %ld\r\n",
           (long)HOME_J2_OFFSET_DEG, (long)HOME_J1_OFFSET_DEG, (long)HOME_J1_RETURN_DEG);
    printf("LS          limit switch states: LS Z=.. J2=.. J1=..\r\n");
    printf("--- end effector servo (TIM1_CH1/PA8, 50Hz) ---\r\n");
    printf("W <us>      pulse 500..2500 (1500=stop for CR servo)\r\n");
    printf("J+ / J- / J0  jog, auto-stop 400ms after last J\r\n");
    printf("GO / GC / GH  gripper open / close / mid (ramped 3us per 10ms)\r\n");
    printf("GO<us> GC<us> set open/close pulse, e.g. GO1680 GC1350\r\n");
    printf("Q           servo status   QR  zero estimate\r\n");
    printf("K           compact status: K p1 p2 p3 p4 en\r\n");
    printf("X<a> <st>   set position without moving, e.g. X3 121920\r\n");
    printf("S           stop all\r\n");
    printf("P           status\r\n");
    printf("Z           zero all\r\n");
    printf("MS <6>      1/16 microstep\r\n");
    printf("SQ<ax> <hz>  pulse test, e.g. SQ1 1000 (0=off)\r\n");
    printf("NOTE: J1 +/-%ld  J2 +/-%ld  J4 +/-%ld steps; Z 0..%ld steps\r\n",
           (long)LIM_J1_STEPS, (long)LIM_J2_STEPS, (long)LIM_J4_STEPS, (long)LIM_Z_MAX);
}

static void Print_Status(void)
{
    printf("STAT P1=%ld P2=%ld P3=%ld P4=%ld T1=%ld T2=%ld T3=%ld T4=%ld EN=%d V=%lu\r\n",
           (long)pos[0], (long)pos[1], (long)pos[2], (long)pos[3],
           (long)todo[0], (long)todo[1], (long)todo[2], (long)todo[3],
           1, (unsigned long)v_nom);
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
                 enabled = 0;   /* 仅状态标志，不阻断运动 */
                 for (ax = 0; ax < NAXIS; ax++) { f_tgt[ax] = 0; f_cur[ax] = 0; todo[ax] = 0; }
                 printf("OK EN=0 (stop, not blocking)\r\n"); }
        return;

    case 'V': case 'v':
        /* V1/V2/V3 单独设某轴速度；V <hz> 设全部 */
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
        /* A<n> <hz2>：单独设置某轴加速度（A3 = 升降解耦） */
        if (line[1] >= '1' && line[1] <= '4' &&
            (line[2] == ' ' || line[2] == '\t' || line[2] == 0)) {
            ax = line[1] - '1';
            v  = strtol(line + 2, 0, 10);
            if (v < 100) v = 100;
            if (v > 20000) v = 20000;
            accel_ax[ax] = (uint32_t)v;
            printf("OK A%d=%ld\r\n", ax + 1, v);
            return;
        }
        v = strtol(line + 1, 0, 10);
        if (v < 100) v = 100;
        if (v > 20000) v = 20000;
        accel_hz2 = (uint32_t)v;
        for (ax = 0; ax < NAXIS; ax++) accel_ax[ax] = (uint32_t)v;
        printf("OK A=%ld (all)\r\n", v);
        return;

    /* ============ 舵机（末端执行器）命令 ============ */
    case 'W': case 'w':          /* W <us> 直接输出脉宽 */
        v = strtol(line + 1, 0, 10);
        if (v < 500 || v > 2500) { printf("ERR W500..W2500\r\n"); return; }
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
        if ((line[0] == 'S' || line[0] == 's') && (line[1] == 'Q' || line[1] == 'q')) {
            /* SQ<axis> <hz>  自检方波 */
            ax = (int)strtol(line + 2, &p, 10);
            v  = strtol(p, 0, 10);
            if (ax < 1 || ax > NAXIS) { printf("ERR axis\r\n"); return; }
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
        if (home_st != HS_IDLE) home_abort = 1;   /* 回零中急停：状态机在 Home_Task 收尾 */
        printf("OK stop\r\n");
        return;

    case 'P': case 'p': Print_Status(); return;

    case 'H': case 'h':          /* 两段式回零：先 Z 后 J2 */
        Home_Begin();
        return;

    case 'L': case 'l':          /* LS：限位开关实时状态（断 24V 可手动按压验证） */
        if (line[1] == 'S' || line[1] == 's') {
            printf("LS Z=%d J2=%d J1=%d%s\r\n",
                   (int)LS_Z(), (int)LS_J2(), (int)LS_Trig(LS_J1_PIN),
                   LS_J1_ENABLED ? "" : " (J1未启用)");
        } else {
            printf("ERR use LS\r\n");
        }
        return;

    case 'K': case 'k':          /* 紧凑状态：K p1 p2 p3 p4 en  （约 20 字符） */
        printf("K %ld %ld %ld %ld %d\r\n",
               (long)pos[0], (long)pos[1], (long)pos[2], (long)pos[3],
               1);
        return;

    case 'Z': case 'z':
        for (ax = 0; ax < NAXIS; ax++) pos[ax] = 0;
        printf("OK Z\r\n");
        return;

    case 'X': case 'x':          /* X<轴> <步数>：直接设定位置计数，不产生运动 */
        ax = (int)strtol(line + 1, &p, 10);
        v  = strtol(p, 0, 10);
        if (ax < 1 || ax > NAXIS) { printf("ERR X<axis> <steps>\r\n"); return; }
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
        ax -= 1;
        if (home_st != HS_IDLE) { printf("ERR HOME BUSY\r\n"); return; }
        /* 硬限位检查：目标 = 当前位置 + 未走完剩余量 + 本次增量
           （排队累加时也不会越界） */
        {
            long hi = 0, lo = 0;
            if (ax == 0) { hi = LIM_J1_STEPS;  lo = -LIM_J1_STEPS; }
            if (ax == 1) { hi = LIM_J2_STEPS;  lo = -LIM_J2_STEPS; }
            if (ax == 2) { hi = LIM_Z_MAX;     lo = LIM_Z_MIN; }
            if (ax == 3) { hi = LIM_J4_STEPS;  lo = -LIM_J4_STEPS; }
            {
                long np = (long)pos[ax] + (long)todo[ax] + v;
                if (np > hi || np < lo) {
                    printf("ERR J%d limit %ld..%ld (now %ld, todo %ld)\r\n",
                           ax + 1, lo, hi, (long)pos[ax], (long)todo[ax]);
                    return;
                }
            }
        }
        /* 运动中保护：同向累加排队；反向直接拒绝（防半途换向丢步/扫撞）
           启动路径用 __disable_irq 原子更新 DIR 与 todo，防止 1ms 中断
           在换向瞬间取到旧方向；printf 一律放在关中断区之外 */
        if (todo[ax] != 0) {
            if ((todo[ax] > 0) != (v > 0)) {
                printf("ERR BUSY%d (moving %ld, reverse rejected)\r\n",
                       ax + 1, (long)todo[ax]);
                return;
            }
            __disable_irq();
            todo[ax] += (int32_t)v;
            __enable_irq();
            printf("OK M%d queued %ld\r\n", ax + 1, (long)todo[ax]);
            return;
        }
        __disable_irq();
        {
            uint8_t hi = (v > 0) ? 1 : 0;
            if (DIR_INV[ax]) hi = (uint8_t)!hi;
            if (hi) GPIO_SetBits(DIR_PORT[ax], DIR_PIN[ax]);
            else    GPIO_ResetBits(DIR_PORT[ax], DIR_PIN[ax]);
            acc[ax]   = 0;
            f_tgt[ax] = v_ax[ax];
            todo[ax]  = (int32_t)v;
        }
        __enable_irq();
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
    printf("SCARA 3-axis ready, SYSCLK=%u Hz\r\n", (unsigned)SystemCoreClock);
    Print_Help();

    while (1) {
        Poll_UART();
        Home_Task();               /* 两段式回零状态机（S 置 home_abort 收尾） */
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
