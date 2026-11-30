/**
 * @file    main.c
 * @brief   4 自由度 SCARA 缩比样机 —— 步进电机控制固件（STM32F103C8T6）
 *
 * 硬件连接（与《接线图_STM32_TMC2209_42BYGH1653》一致）
 *   STEP : PA0(J1) PA1(J2) PA2(J3) PA3(J4)     -> 4 x TMC2209
 *   DIR  : PB0     PB1     PB10    PB11
 *   EN   : PB12（低有效，四轴共用）
 *   LIMIT: PB13(J1原点) PB14(Z上) PB15(Z下) PA8(J2)
 *   UART1: PA9(TX) PA10(RX) 115200  -> CH340 -> PC
 *   LED  : PC13（板载，低电平亮）
 *
 * 步进脉冲生成：TIM3 100 kHz 时基 + 软件 DDS 累加，输出频率即脉冲频率
 * 运动规划    ：梯形速度曲线，1 ms 周期更新
 *
 * 串口指令（以 \r 或 \n 结尾）
 *   V <轴0-3> <最大速度 步/s>      例: V 0 2000
 *   A <轴0-3> <加速度 步/s^2>      例: A 0 20000
 *   M <轴0-3> <相对步数, 可负>     例: M 0 3200
 *   I <轴0-3> <寸动步数>           例: I 0 20   (低速寸动)
 *   P                              打印四轴位置
 *   Z                              位置清零
 *   E <0|1>                        使能 / 失能
 *   ?                              帮助
 */
#include "stm32f10x.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define AXIS_NUM        4
#define TICK_HZ         100000U          /* TIM3 中断频率 100 kHz */
#define MAX_FREQ        40000U           /* 单轴最大脉冲频率 40 kHz */
#define MIN_FREQ        20U              /* 起步频率下限 */
#define TICK_PER_MS     (TICK_HZ / 1000U)

/* ---------------- 引脚定义 ---------------- */
static GPIO_TypeDef *STEP_PORT[AXIS_NUM] = {GPIOA, GPIOA, GPIOA, GPIOA};
static const uint16_t STEP_PIN[AXIS_NUM] = {GPIO_Pin_0, GPIO_Pin_1, GPIO_Pin_2, GPIO_Pin_3};
static GPIO_TypeDef *DIR_PORT[AXIS_NUM]  = {GPIOB, GPIOB, GPIOB, GPIOB};
static const uint16_t DIR_PIN[AXIS_NUM]  = {GPIO_Pin_0, GPIO_Pin_1, GPIO_Pin_10, GPIO_Pin_11};

#define EN_PORT     GPIOB
#define EN_PIN      GPIO_Pin_12

typedef struct {
    GPIO_TypeDef *port;
    uint16_t      pin;
    const char   *name;
} Limit_t;

static const Limit_t LIMIT[AXIS_NUM] = {
    {GPIOB, GPIO_Pin_13, "J1原点"},
    {GPIOA, GPIO_Pin_8,  "J2限位"},
    {GPIOB, GPIO_Pin_14, "Z上限"},
    {GPIOB, GPIO_Pin_15, "Z下限"},
};

/* ---------------- 轴状态 ---------------- */
typedef struct {
    volatile int32_t  pos;          /* 当前位置（步） */
    volatile uint32_t acc;          /* DDS 累加器 */
    volatile uint32_t freq;         /* 当前频率 步/s */
    volatile uint32_t fmax;         /* 最大速度 步/s */
    volatile uint32_t accel;        /* 加速度 步/s^2 */
    volatile int32_t  remain;       /* 剩余步数（带符号） */
    volatile uint8_t  pulse;        /* 脉冲高电平标志 */
    volatile uint8_t  moving;
} Axis_t;

static Axis_t axis[AXIS_NUM];
static volatile uint16_t tick_ms_cnt = 0;
static volatile uint8_t  ms_flag = 0;

/* ---------------- 串口环形缓冲 ---------------- */
#define RXBUF_SIZE 128
static volatile uint8_t  rxbuf[RXBUF_SIZE];
static volatile uint16_t rx_head = 0, rx_tail = 0;

/* ==================================================================
 *  初始化
 * ================================================================== */
static void LED_Init(void)
{
    GPIO_InitTypeDef g;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC, ENABLE);
    g.GPIO_Pin   = GPIO_Pin_13;
    g.GPIO_Mode  = GPIO_Mode_Out_PP;
    g.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_Init(GPIOC, &g);
    GPIO_SetBits(GPIOC, GPIO_Pin_13);          /* 灭（低电平亮） */
}

static void Motor_GPIO_Init(void)
{
    GPIO_InitTypeDef g;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    /* STEP: PA0~PA3 推挽输出 */
    g.GPIO_Mode  = GPIO_Mode_Out_PP;
    g.GPIO_Speed = GPIO_Speed_50MHz;

    g.GPIO_Pin = GPIO_Pin_0 | GPIO_Pin_1 | GPIO_Pin_2 | GPIO_Pin_3;
    GPIO_Init(GPIOA, &g);

    /* DIR: PB0 PB1 PB10 PB11 ; EN: PB12 */
    g.GPIO_Pin = GPIO_Pin_0 | GPIO_Pin_1 | GPIO_Pin_10 | GPIO_Pin_11 | GPIO_Pin_12;
    GPIO_Init(GPIOB, &g);

    /* 上电默认：EN 拉高 = 失能；DIR 全低 */
    GPIO_SetBits(EN_PORT, EN_PIN);
    GPIO_ResetBits(GPIOB, GPIO_Pin_0 | GPIO_Pin_1 | GPIO_Pin_10 | GPIO_Pin_11);

    /* LIMIT: PB13 PB14 PB15 PA8 上拉输入 */
    g.GPIO_Mode = GPIO_Mode_IPU;
    g.GPIO_Pin  = GPIO_Pin_13 | GPIO_Pin_14 | GPIO_Pin_15;
    GPIO_Init(GPIOB, &g);
    g.GPIO_Pin  = GPIO_Pin_8;
    GPIO_Init(GPIOA, &g);
}

static void USART1_Init(uint32_t baud)
{
    GPIO_InitTypeDef g;
    USART_InitTypeDef u;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_USART1 | RCC_APB2Periph_GPIOA, ENABLE);

    g.GPIO_Pin   = GPIO_Pin_9;                 /* TX */
    g.GPIO_Mode  = GPIO_Mode_AF_PP;
    g.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &g);

    g.GPIO_Pin  = GPIO_Pin_10;                 /* RX */
    g.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(GPIOA, &g);

    u.USART_BaudRate            = baud;
    u.USART_WordLength          = USART_WordLength_8b;
    u.USART_StopBits            = USART_StopBits_1;
    u.USART_Parity              = USART_Parity_No;
    u.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
    u.USART_Mode                = USART_Mode_Rx | USART_Mode_Tx;
    USART_Init(USART1, &u);

    USART_ITConfig(USART1, USART_IT_RXNE, ENABLE);
    {
        NVIC_InitTypeDef nv;
        nv.NVIC_IRQChannel                   = USART1_IRQn;
        nv.NVIC_IRQChannelPreemptionPriority = 2;
        nv.NVIC_IRQChannelSubPriority        = 0;
        nv.NVIC_IRQChannelCmd                = ENABLE;
        NVIC_Init(&nv);
    }
    USART_Cmd(USART1, ENABLE);
}

static void TIM3_100kHz_Init(void)
{
    TIM_TimeBaseInitTypeDef t;
    NVIC_InitTypeDef n;

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);

    /* 72 MHz / 72 = 1 MHz ; /10 = 100 kHz */
    t.TIM_Prescaler         = 72 - 1;
    t.TIM_Period            = 10 - 1;
    t.TIM_CounterMode       = TIM_CounterMode_Up;
    t.TIM_ClockDivision     = TIM_CKD_DIV1;
    t.TIM_RepetitionCounter = 0;
    TIM_TimeBaseInit(TIM3, &t);

    TIM_ClearITPendingBit(TIM3, TIM_IT_Update);
    TIM_ITConfig(TIM3, TIM_IT_Update, ENABLE);

    n.NVIC_IRQChannel                   = TIM3_IRQn;
    n.NVIC_IRQChannelPreemptionPriority = 0;
    n.NVIC_IRQChannelSubPriority        = 0;
    n.NVIC_IRQChannelCmd                = ENABLE;
    NVIC_Init(&n);

    TIM_Cmd(TIM3, ENABLE);
}

/* ==================================================================
 *  中断
 * ================================================================== */
void TIM3_IRQHandler(void)
{
    uint8_t  i;
    Axis_t  *a;

    if (TIM_GetITStatus(TIM3, TIM_IT_Update) == RESET) return;
    TIM_ClearITPendingBit(TIM3, TIM_IT_Update);

    for (i = 0; i < AXIS_NUM; i++) {
        a = &axis[i];

        /* 上一拍的脉冲拉低（脉宽 = 10 us） */
        if (a->pulse) {
            GPIO_ResetBits(STEP_PORT[i], STEP_PIN[i]);
            a->pulse = 0;
        }

        if (a->freq == 0 || a->remain == 0) continue;

        a->acc += a->freq;
        if (a->acc >= TICK_HZ) {
            a->acc -= TICK_HZ;
            GPIO_SetBits(STEP_PORT[i], STEP_PIN[i]);
            a->pulse = 1;
            if (a->remain > 0) { a->remain--; a->pos++; }
            else               { a->remain++; a->pos--; }
        }
    }

    if (++tick_ms_cnt >= TICK_PER_MS) {
        tick_ms_cnt = 0;
        ms_flag = 1;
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

/* ---- Keil: 不用 semihosting，printf 走 fputc -> USART1 ---- */
#pragma import(__use_no_semihosting)
struct __FILE { int handle; };
FILE __stdout;
void _sys_exit(int x) { x = x; }
void _ttywrch(int ch) { ch = ch; }

/* printf 重定向到 USART1 */
int fputc(int ch, FILE *f)
{
    while (USART_GetFlagStatus(USART1, USART_FLAG_TXE) == RESET);
    USART_SendData(USART1, (uint16_t)ch);
    return ch;
}

/* ==================================================================
 *  1 ms 任务：梯形速度规划 + 限位保护
 * ================================================================== */
static void Axis_Stop(uint8_t i)
{
    axis[i].freq   = 0;
    axis[i].remain = 0;
    axis[i].acc    = 0;
    axis[i].moving = 0;
    GPIO_ResetBits(STEP_PORT[i], STEP_PIN[i]);
}

static void Motion_Tick_1ms(void)
{
    uint8_t i;
    uint32_t brake;
    int32_t  rem;

    /* 硬限位保护：仅 Z 轴上下限急停（J1/J2 原点开关只读状态，供回零用） */
    for (i = 2; i < AXIS_NUM; i++) {
        if (GPIO_ReadInputDataBit(LIMIT[i].port, LIMIT[i].pin) == Bit_RESET) {
            Axis_Stop(i);
        }
    }

    for (i = 0; i < AXIS_NUM; i++) {        Axis_t *a = &axis[i];
        rem = a->remain;
        if (rem == 0) {
            if (a->freq) { a->freq = 0; a->moving = 0; }
            continue;
        }
        a->moving = 1;

        if (a->freq == 0 && a->remain == 0) continue;

        rem = (a->remain > 0) ? a->remain : -a->remain;

        /* 加速 */
        if (a->freq < a->fmax) {
            a->freq += a->accel / 1000U;
            if (a->freq < MIN_FREQ) a->freq = MIN_FREQ;
            if (a->freq > a->fmax)  a->freq = a->fmax;
            if (a->freq > MAX_FREQ) a->freq = MAX_FREQ;
        }

        /* 制动距离 = v^2 / (2a)，留 1 步余量 */
        brake = (a->freq * a->freq) / (2U * (a->accel ? a->accel : 1U));
        if ((uint32_t)rem <= brake + 1U) {
            a->freq -= a->accel / 1000U;
            if ((int32_t)a->freq <= (int32_t)MIN_FREQ) a->freq = MIN_FREQ;
        }

        /* 距离过短时直接限速，避免过冲 */
        if ((uint32_t)rem <= 2U && a->freq > 3U * MIN_FREQ) a->freq = 3U * MIN_FREQ;
    }
}

/* ==================================================================
 *  串口命令解析
 * ================================================================== */
static void Print_Help(void)
{
    printf("\r\n=== SCARA 4-axis stepper ctrl ===\r\n");
    printf("V <ax 0-3> <hz>     set max speed   e.g. V 0 2000\r\n");
    printf("A <ax> <hz2>        set accel       e.g. A 0 20000\r\n");
    printf("M <ax> <steps>      move relative   e.g. M 0 3200\r\n");
    printf("I <ax> <steps>      jog (slow)      e.g. I 0 20\r\n");
    printf("P                   print positions + limits\r\n");
    printf("Z                   zero positions\r\n");
    printf("E <0|1>             disable / enable\r\n");
    printf("?                   help\r\n");
}

static void Print_Pos(void)
{
    printf("P: %ld %ld %ld %ld  L:%d%d%d%d\r\n",
           (long)axis[0].pos, (long)axis[1].pos,
           (long)axis[2].pos, (long)axis[3].pos,
           (GPIO_ReadInputDataBit(LIMIT[0].port, LIMIT[0].pin) == Bit_RESET),
           (GPIO_ReadInputDataBit(LIMIT[1].port, LIMIT[1].pin) == Bit_RESET),
           (GPIO_ReadInputDataBit(LIMIT[2].port, LIMIT[2].pin) == Bit_RESET),
           (GPIO_ReadInputDataBit(LIMIT[3].port, LIMIT[3].pin) == Bit_RESET));
}

static void Exec(char *line)
{
    char cmd;
    int  idx;
    long val;
    char *p;

    while (*line == ' ' || *line == '\t') line++;
    if (*line == '\0') return;
    cmd = line[0];
    p   = line + 1;

    switch (cmd) {
    case 'V': case 'v': case 'A': case 'a': case 'M': case 'm': case 'I': case 'i':
        idx = (int)strtol(p, &p, 10);
        val = strtol(p, &p, 10);
        if (idx < 0 || idx >= AXIS_NUM) { printf("ERR: axis\r\n"); return; }
        if (cmd == 'V' || cmd == 'v') {
            if (val < MIN_FREQ) val = MIN_FREQ;
            if (val > MAX_FREQ) val = MAX_FREQ;
            axis[idx].fmax = (uint32_t)val;
            printf("OK V%d=%ld\r\n", idx, val);
        } else if (cmd == 'A' || cmd == 'a') {
            if (val < 100) val = 100;
            axis[idx].accel = (uint32_t)val;
            printf("OK A%d=%ld\r\n", idx, val);
        } else if (cmd == 'M' || cmd == 'm') {
            if (val == 0) { printf("ERR\r\n"); return; }
            if (val > 0) GPIO_SetBits(DIR_PORT[idx], DIR_PIN[idx]);
            else         GPIO_ResetBits(DIR_PORT[idx], DIR_PIN[idx]);
            axis[idx].remain = (int32_t)val;
            axis[idx].acc    = 0;
            printf("OK M%d %ld\r\n", idx, val);
        } else {                        /* 寸动：临时限速 */
            axis[idx].fmax = 400U;
            if (val > 0) GPIO_SetBits(DIR_PORT[idx], DIR_PIN[idx]);
            else         GPIO_ResetBits(DIR_PORT[idx], DIR_PIN[idx]);
            axis[idx].remain = (int32_t)val;
            axis[idx].acc    = 0;
            printf("OK I%d %ld\r\n", idx, val);
        }
        break;

    case 'P': case 'p': Print_Pos(); break;
    case 'Z': case 'z':
        axis[0].pos = axis[1].pos = axis[2].pos = axis[3].pos = 0;
        printf("OK Z\r\n");
        break;
    case 'E': case 'e':
        val = strtol(p, &p, 10);
        if (val) { GPIO_ResetBits(EN_PORT, EN_PIN); printf("OK EN=1\r\n"); }
        else     { GPIO_SetBits(EN_PORT, EN_PIN);   printf("OK EN=0\r\n"); }
        break;
    case '?': Print_Help(); break;
    default:  printf("ERR: cmd\r\n"); break;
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
        } else if (ch >= 0x20 && ch <= 0x7E) {      /* 丢弃串口毛刺/不可打印字符 */
            if (n < sizeof(line) - 1) line[n++] = ch;
        }
    }
}

/* ==================================================================
 *  main
 * ================================================================== */
int main(void)
{
    uint8_t i;
    uint32_t led_cnt = 0;

    LED_Init();
    Motor_GPIO_Init();
    USART1_Init(115200);
    TIM3_100kHz_Init();

    for (i = 0; i < AXIS_NUM; i++) {
        axis[i].pos   = 0;
        axis[i].acc   = 0;
        axis[i].freq  = 0;
        axis[i].fmax  = 2000;
        axis[i].accel = 20000;
        axis[i].remain = 0;
        axis[i].pulse = 0;
        axis[i].moving = 0;
    }

    printf("\r\nSCARA 4-DOF proto ready, SYSCLK=%u Hz\r\n", (unsigned)SystemCoreClock);
    Print_Help();

    while (1) {
        Poll_UART();

        if (ms_flag) {
            ms_flag = 0;
            Motion_Tick_1ms();

            if (++led_cnt >= 500) {          /* 500 ms 翻转一次 LED */
                led_cnt = 0;
                GPIO_WriteBit(GPIOC, GPIO_Pin_13,
                              (BitAction)(1 - GPIO_ReadOutputDataBit(GPIOC, GPIO_Pin_13)));
            }
        }
    }
}
