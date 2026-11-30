/**
 * @file    main.c
 * @brief   单轴步进电机空转测试固件（STM32F103C8T6 + TMC2209 + 42BYGH1653）
 *
 * 硬件连接（与接线图 J1 一路一致）
 *   STEP : PA0        -> TMC2209 1A 侧 STEP
 *   DIR  : PB0
 *   EN   : PB12（低有效，四轴共用使能）
 *   UART1: PA9(TX) / PA10(RX)  115200  -> CH340 -> PC (COM10)
 *   LED  : PC13（板载，低电平亮）
 *
 * 原理
 *   TIM3 产生 100 kHz 时基中断，在中断里用"DDS 累加器"输出脉冲：
 *       每次中断 acc += f_cur；当 acc >= 100000 时输出一个脉冲、acc 减去 100000
 *   这样脉冲频率恰好等于 f_cur（步/秒），且能精确计数。
 *   1 ms 任务里让 f_cur 以 accel 的斜率逼近 f_target，实现加减速，避免失步。
 *
 * 串口指令（回车/换行结束，波特率 115200）
 *   ?              帮助
 *   E <0|1>        失能 / 使能（EN 拉高=失能，电机可自由转动）
 *   V <步/s>       连续运转速度，0 = 停转        例：V 2000
 *   R <r/min>      按转速设定（1/16 细分 3200 步/转） 例：R 60
 *   A <步/s^2>     加速度                        例：A 8000
 *   D <0|1>        方向（0=正转 1=反转）
 *   M <步数>       走 N 步后自动停（可负）
 *   J <步数>       寸动：低速（400 步/s）走 N 步
 *   S              立即减速停转
 *   P              打印状态
 *   Z              位置清零
 */
#include "stm32f10x.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---------------- 参数 ---------------- */
#define TICK_HZ         100000U          /* TIM3 中断频率 100 kHz */
#define TICK_PER_MS     (TICK_HZ / 1000U)
#define MAX_FREQ        6000U            /* 实测安全上限：约 112 r/min */
#define MIN_FREQ        10U
#define CREEP_FREQ      50U              /* 收尾补步速度 */
#define STEPS_PER_REV   3200U            /* 200 步/转 × 16 细分 */
#define JOG_FREQ        400U             /* 寸动速度 步/s */

/* ---------------- 引脚 ---------------- */
#define STEP_PORT   GPIOA
#define STEP_PIN    GPIO_Pin_0
#define DIR_PORT    GPIOB
#define DIR_PIN     GPIO_Pin_0
#define EN_PORT     GPIOB
#define EN_PIN      GPIO_Pin_12
#define SLP_PORT    GPIOA            /* DRV8825 睡眠脚：高=工作 */
#define SLP_PIN     GPIO_Pin_4
#define RST_PORT    GPIOA            /* DRV8825 复位脚：高=正常 */
#define RST_PIN     GPIO_Pin_5
#define MS1_PORT    GPIOB            /* DRV8825 细分选择 M0 */
#define MS1_PIN     GPIO_Pin_6
#define MS2_PORT    GPIOB            /* M1 */
#define MS2_PIN     GPIO_Pin_7
#define MS3_PORT    GPIOB            /* M2 */
#define MS3_PIN     GPIO_Pin_8
#define LED_PORT    GPIOC
#define LED_PIN     GPIO_Pin_13

/* ---------------- 状态 ---------------- */
static volatile int32_t  pos        = 0;      /* 当前位置（步） */
static volatile uint32_t acc        = 0;      /* DDS 累加器 */
static volatile uint32_t f_cur      = 0;      /* 当前脉冲频率 步/s */
static volatile uint32_t f_tgt      = 0;      /* 目标频率 步/s */
static volatile uint32_t accel_hz2  = 8000;   /* 加速度 步/s^2 */
static volatile uint32_t v_nom      = 2000;   /* 额定运行速度 步/s（V/R 设定） */
static volatile int32_t  steps_todo = 0;      /* 剩余步数（带符号） */
static volatile uint8_t  cont_mode  = 0;      /* 1 = 连续运转 */
static volatile uint8_t  pulse      = 0;      /* 脉冲高电平标志 */
static volatile uint8_t  dir_pos    = 0;      /* 1=正转 */
static volatile uint8_t  enabled    = 0;      /* 1 = 使能 */
static volatile uint32_t tot_pulses = 0;      /* 累计脉冲（诊断） */
static volatile uint8_t  sq_mode    = 0;      /* 1 = 50%% 占空比方波测试 */
static volatile uint32_t sq_half    = 500;    /* 半周期计数值 */
static volatile uint32_t sq_cnt     = 0;
static volatile uint16_t t_ms       = 0;
static volatile uint8_t  ms_flag    = 0;

/* ---------------- 串口接收缓冲 ---------------- */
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
    g.GPIO_Pin   = LED_PIN;
    g.GPIO_Mode  = GPIO_Mode_Out_PP;
    g.GPIO_Speed = GPIO_Speed_2MHz;
    GPIO_Init(LED_PORT, &g);
    GPIO_SetBits(LED_PORT, LED_PIN);            /* 灭 */
}

static void Motor_GPIO_Init(void)
{
    GPIO_InitTypeDef g;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    g.GPIO_Mode  = GPIO_Mode_Out_PP;
    g.GPIO_Speed = GPIO_Speed_50MHz;

    g.GPIO_Pin = STEP_PIN;
    GPIO_Init(STEP_PORT, &g);

    g.GPIO_Pin = DIR_PIN | EN_PIN;
    GPIO_Init(DIR_PORT, &g);

    /* DRV8825 的 SLP / RST：必须为高，否则驱动器不出电流 */
    g.GPIO_Pin = SLP_PIN | RST_PIN;
    GPIO_Init(SLP_PORT, &g);
    GPIO_SetBits(SLP_PORT, SLP_PIN | RST_PIN);

    /* MS1/2/3：默认 1/16 细分（DRV8825: M0=0, M1=0, M2=1） */
    g.GPIO_Pin = MS1_PIN | MS2_PIN | MS3_PIN;
    GPIO_Init(MS1_PORT, &g);
    GPIO_ResetBits(MS1_PORT, MS1_PIN | MS2_PIN);
    GPIO_SetBits(MS3_PORT, MS3_PIN);

    GPIO_ResetBits(DIR_PORT, DIR_PIN);          /* 默认正转 */
    GPIO_SetBits(EN_PORT, EN_PIN);              /* 默认失能 */
}

static void USART1_Init(uint32_t baud)
{
    GPIO_InitTypeDef  g;
    USART_InitTypeDef u;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_USART1 | RCC_APB2Periph_GPIOA, ENABLE);

    g.GPIO_Pin   = GPIO_Pin_9;                  /* TX */
    g.GPIO_Mode  = GPIO_Mode_AF_PP;
    g.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &g);

    g.GPIO_Pin  = GPIO_Pin_10;                  /* RX */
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

static void TIM3_Init(void)
{
    TIM_TimeBaseInitTypeDef t;
    NVIC_InitTypeDef n;
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);

    /* 72 MHz / 72 = 1 MHz ; / 10 = 100 kHz */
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
    if (TIM_GetITStatus(TIM3, TIM_IT_Update) == RESET) return;
    TIM_ClearITPendingBit(TIM3, TIM_IT_Update);

    /* 方波测试模式：50% 占空比，便于万用表/示波器观测 */
    if (sq_mode) {
        if (++sq_cnt >= sq_half) {
            sq_cnt = 0;
            if (GPIO_ReadOutputDataBit(STEP_PORT, STEP_PIN))
                GPIO_ResetBits(STEP_PORT, STEP_PIN);
            else
                GPIO_SetBits(STEP_PORT, STEP_PIN);
        }
        if (++t_ms >= TICK_PER_MS) { t_ms = 0; ms_flag = 1; }
        return;
    }

    /* 上一个脉冲拉低（脉宽 = 10 us，TMC2209 要求 >100 ns） */
    if (pulse) {
        GPIO_ResetBits(STEP_PORT, STEP_PIN);
        pulse = 0;
    }

    if (f_cur && (cont_mode || steps_todo != 0)) {
        acc += f_cur;
        if (acc >= TICK_HZ) {
            acc -= TICK_HZ;
            GPIO_SetBits(STEP_PORT, STEP_PIN);
            pulse = 1;
            tot_pulses++;
            if (steps_todo > 0)      { steps_todo--; pos++; }
            else if (steps_todo < 0) { steps_todo++; pos--; }
            else if (cont_mode)      { if (dir_pos) pos++; else pos--; }
        }
    }

    if (++t_ms >= TICK_PER_MS) { t_ms = 0; ms_flag = 1; }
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

/* printf 重定向到 USART1（不要 semihosting） */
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

/* ==================================================================
 *  1 ms：加减速规划
 * ================================================================== */
static void Tick_1ms(void)
{
    uint32_t d;
    int32_t  rem;

    if (!enabled) { f_tgt = 0; }
    if (!cont_mode && steps_todo == 0) f_tgt = 0;

    /* 定位模式下按制动距离提前减速 */
    if (!cont_mode && steps_todo != 0) {
        rem = (steps_todo > 0) ? steps_todo : -steps_todo;
        if (rem <= (int32_t)((f_cur * f_cur) / (2U * (accel_hz2 ? accel_hz2 : 1U))) + 2)
            f_tgt = 0;

        /* 收尾：已停住但还有步数没走完 -> 低速补齐，避免卡死 */
        if (enabled && f_cur < CREEP_FREQ && f_tgt == 0)
            f_tgt = CREEP_FREQ;
    }

    d = accel_hz2 / 1000U;                     /* 每毫秒允许变化量 */
    if (d == 0) d = 1;

    if (f_cur < f_tgt) {
        f_cur += d;
        if (f_cur > f_tgt) f_cur = f_tgt;
        if (f_cur < MIN_FREQ) f_cur = MIN_FREQ;
    } else if (f_cur > f_tgt) {
        if (f_cur > d + MIN_FREQ) f_cur -= d;
        else                      f_cur = 0;
    }

    if (f_cur > MAX_FREQ) f_cur = MAX_FREQ;

    /* 定位结束：清掉连续标志残留 */
    if (!cont_mode && steps_todo == 0 && f_cur == 0) {
        acc = 0;
    }
}

/* ==================================================================
 *  命令解析
 * ================================================================== */
static void Print_Help(void)
{
    printf("\r\n===== 1-axis stepper test =====\r\n");
    printf("?           help\r\n");
    printf("E <0|1>     disable / enable\r\n");
    printf("V <hz>      continuous speed (0=stop)   e.g. V 2000\r\n");
    printf("R <rpm>     speed by rpm (3200 step/rev) e.g. R 60\r\n");
    printf("A <hz2>     acceleration                e.g. A 8000\r\n");
    printf("D <0|1>     direction\r\n");
    printf("M <steps>   move N steps then stop      e.g. M 3200\r\n");
    printf("J <steps>   jog at 400 step/s\r\n");
    printf("S           stop (ramp down)\r\n");
    printf("SLP <0|1>   DRV8825 SLP pin (PA4, 1=work)\r\n");
    printf("RST <0|1>   DRV8825 RST pin (PA5, 1=normal)\r\n");
    printf("SQ <hz>     50%% duty square wave on STEP (meter test), SQ 0 = off\r\n");
    printf("MS <0-6>    microstep: 0=1 1=1/2 2=1/4 3=1/8 4=DRV1/16 5=DRV1/32 6=TMC1/16\r\n");
    printf("P           status\r\n");
    printf("Z           zero position\r\n");
}

static void Print_Status(void)
{
    printf("STAT POS=%ld SPD=%lu TGT=%lu VNOM=%lu ACC=%lu DIR=%d EN=%d TODO=%ld MODE=%s TOT=%lu\r\n",
           (long)pos, (unsigned long)f_cur, (unsigned long)f_tgt,
           (unsigned long)v_nom, (unsigned long)accel_hz2,
           (GPIO_ReadOutputDataBit(DIR_PORT, DIR_PIN) ? 1 : 0),
           (int)enabled, (long)steps_todo,
           cont_mode ? "CONT" : "STEP", (unsigned long)tot_pulses);
}

static void Exec(char *line)
{
    char   cmd;
    char  *p;
    long   v;

    while (*line == ' ' || *line == '\t') line++;
    if (*line == '\0') return;

    /* 三字母指令：SLP / RST（控制 DRV8825 的睡眠与复位脚） */
    if (strncmp(line, "SLP", 3) == 0 || strncmp(line, "slp", 3) == 0) {
        v = strtol(line + 3, 0, 10);
        if (v) { GPIO_SetBits(SLP_PORT, SLP_PIN);   printf("OK SLP=1 (work)\r\n"); }
        else   { GPIO_ResetBits(SLP_PORT, SLP_PIN); printf("OK SLP=0 (sleep)\r\n"); }
        return;
    }
    if (strncmp(line, "RST", 3) == 0 || strncmp(line, "rst", 3) == 0) {
        v = strtol(line + 3, 0, 10);
        if (v) { GPIO_SetBits(RST_PORT, RST_PIN);   printf("OK RST=1 (normal)\r\n"); }
        else   { GPIO_ResetBits(RST_PORT, RST_PIN); printf("OK RST=0 (reset)\r\n"); }
        return;
    }
    /* MS <0-5>：DRV8825 细分表  000=1 100=1/2 010=1/4 110=1/8 001=1/16 101=1/32 */
    if ((line[0] == 'M' || line[0] == 'm') &&
        (line[1] == 'S' || line[1] == 's')) {
        unsigned int m0, m1, m2;
        v = strtol(line + 2, 0, 10);
        if (v < 0) v = 0;
        if (v > 6) v = 6;
        switch ((int)v) {
        case 0: m0 = 0; m1 = 0; m2 = 0; break;   /* 1/1   */
        case 1: m0 = 1; m1 = 0; m2 = 0; break;   /* 1/2   */
        case 2: m0 = 0; m1 = 1; m2 = 0; break;   /* 1/4   */
        case 3: m0 = 1; m1 = 1; m2 = 0; break;   /* 1/8   */
        case 4: m0 = 0; m1 = 0; m2 = 1; break;   /* DRV 1/16  */
        case 5: m0 = 1; m1 = 0; m2 = 1; break;   /* DRV 1/32  */
        default:m0 = 1; m1 = 1; m2 = 0; break;   /* TMC2209 1/16 */
        }
        if (m0) GPIO_SetBits(MS1_PORT, MS1_PIN); else GPIO_ResetBits(MS1_PORT, MS1_PIN);
        if (m1) GPIO_SetBits(MS2_PORT, MS2_PIN); else GPIO_ResetBits(MS2_PORT, MS2_PIN);
        if (m2) GPIO_SetBits(MS3_PORT, MS3_PIN); else GPIO_ResetBits(MS3_PORT, MS3_PIN);
        printf("OK MS=%ld (%u%u%u)\r\n", v, m0, m1, m2);
        return;
    }

    /* SQ <hz>：在 STEP 上输出 50% 占空比方波（供万用表验证），SQ 0 退出 */
    if ((line[0] == 'Q' || line[0] == 'q') &&
        (line[1] == ' ' || line[1] == '\0')) {
        v = strtol(line + 1, 0, 10);
        if (v > 0) {
            if (v > 5000) v = 5000;
            sq_half = TICK_HZ / (2U * (uint32_t)v);
            sq_cnt  = 0;
            sq_mode = 1;
            printf("OK SQ=%ld Hz (50%% duty, STEP pin)\r\n", v);
        } else {
            sq_mode = 0;
            GPIO_ResetBits(STEP_PORT, STEP_PIN);
            printf("OK SQ off\r\n");
        }
        return;
    }

    cmd = *line;
    p   = line + 1;

    switch (cmd) {
    case '?':
        Print_Help();
        break;

    case 'E': case 'e':
        v = strtol(p, 0, 10);
        if (v) { GPIO_ResetBits(EN_PORT, EN_PIN); enabled = 1; printf("OK EN=1\r\n"); }
        else   { GPIO_SetBits(EN_PORT, EN_PIN);   enabled = 0; f_tgt = 0;
                 cont_mode = 0; steps_todo = 0;
                 printf("OK EN=0\r\n"); }
        break;

    case 'V': case 'v':
        v = strtol(p, 0, 10);
        if (v < 0) v = 0;
        if (v > (long)MAX_FREQ) v = (long)MAX_FREQ;
        v_nom = (uint32_t)v;
        if (v == 0) { f_tgt = 0; cont_mode = 0; printf("OK stop\r\n"); }
        else {
            if (!enabled) { printf("ERR: not enabled (send E 1)\r\n"); break; }
            steps_todo = 0; cont_mode = 1; f_tgt = v_nom;
            printf("OK V=%ld\r\n", v);
        }
        break;

    case 'R': case 'r':
        v = strtol(p, 0, 10);
        if (v < 0) v = 0;
        v = v * (long)STEPS_PER_REV / 60L;            /* rpm -> step/s */
        if (v > (long)MAX_FREQ) v = (long)MAX_FREQ;
        v_nom = (uint32_t)v;
        if (v == 0) { f_tgt = 0; cont_mode = 0; printf("OK stop\r\n"); }
        else {
            if (!enabled) { printf("ERR: not enabled (send E 1)\r\n"); break; }
            steps_todo = 0; cont_mode = 1; f_tgt = v_nom;
            printf("OK R -> %ld step/s\r\n", v);
        }
        break;

    case 'A': case 'a':
        v = strtol(p, 0, 10);
        if (v < 100) v = 100;
        if (v > 20000L) v = 20000L;      /* 实测安全上限 */
        accel_hz2 = (uint32_t)v;
        printf("OK A=%ld\r\n", v);
        break;

    case 'D': case 'd':
        v = strtol(p, 0, 10);
        if (v) { GPIO_SetBits(DIR_PORT, DIR_PIN); dir_pos = 1; }
        else   { GPIO_ResetBits(DIR_PORT, DIR_PIN); dir_pos = 0; }
        printf("OK DIR=%ld\r\n", v ? 1 : 0);
        break;

    case 'M': case 'm':
        v = strtol(p, 0, 10);
        if (v == 0) { printf("ERR: steps=0\r\n"); break; }
        if (!enabled) { printf("ERR: not enabled (send E 1)\r\n"); break; }
        if (v > 0) { GPIO_SetBits(DIR_PORT, DIR_PIN); dir_pos = 1; }
        else       { GPIO_ResetBits(DIR_PORT, DIR_PIN); dir_pos = 0; }
        cont_mode = 0;
        steps_todo = (int32_t)v;
        acc = 0;
        f_tgt = v_nom ? v_nom : 2000;
        if (f_tgt < JOG_FREQ) f_tgt = JOG_FREQ;
        printf("OK M %ld\r\n", v);
        break;

    case 'J': case 'j':
        v = strtol(p, 0, 10);
        if (v == 0) { printf("ERR: steps=0\r\n"); break; }
        if (!enabled) { printf("ERR: not enabled (send E 1)\r\n"); break; }
        if (v > 0) { GPIO_SetBits(DIR_PORT, DIR_PIN); dir_pos = 1; }
        else       { GPIO_ResetBits(DIR_PORT, DIR_PIN); dir_pos = 0; }
        cont_mode = 0;
        steps_todo = (int32_t)v;
        acc = 0;
        f_tgt = JOG_FREQ;
        printf("OK J %ld\r\n", v);
        break;

    case 'S': case 's':
        f_tgt = 0; cont_mode = 0;
        printf("OK stop\r\n");
        break;

    case 'P': case 'p':
        Print_Status();
        break;

    case 'Z': case 'z':
        pos = 0;
        printf("OK Z\r\n");
        break;

    default:
        printf("ERR: unknown cmd '%c' (? for help)\r\n", cmd);
        break;
    }
}

static void Poll_UART(void)
{
    static char    line[64];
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
    uint32_t led_cnt = 0;

    LED_Init();
    Motor_GPIO_Init();
    USART1_Init(115200);
    TIM3_Init();

    printf("\r\n\r\n1-axis stepper test ready, SYSCLK=%u Hz\r\n",
           (unsigned)SystemCoreClock);
    Print_Help();

    while (1) {
        Poll_UART();

        if (ms_flag) {
            ms_flag = 0;
            Tick_1ms();

            if (++led_cnt >= 500) {
                led_cnt = 0;
                GPIO_WriteBit(LED_PORT, LED_PIN,
                              (BitAction)(1 - GPIO_ReadOutputDataBit(LED_PORT, LED_PIN)));
            }
        }
    }
}
