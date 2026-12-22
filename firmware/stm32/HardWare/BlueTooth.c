#include "stm32f10x.h"
#include "PWM.h"
#include "PetAction.h"
#include "Face_Config.h"
#include <string.h>

/*
 * ESP-01 link version (file name kept as BlueTooth.c so the Keil
 * project file does not need to change).
 *
 * USART1 (PA9/PA10, 9600)   : SU-03T1 voice module, one-byte codes
 *                             0x29..0x49, unchanged from the original.
 * USART3 (PB10/PB11, 115200): ESP-01 bridge, one text line per message.
 *   ESP -> STM32 : "CMD:forward\n"  "CMD:forward:hold\n"
 *                  "TTS:<utf-8 text>\n"  "PING\n"
 *   STM32 -> ESP : "STATUS:online\n"  "STATUS:forward\n"
 *                  "ASR:<recognised command word>\n"
 *
 * "CMD:forward"      runs the action for its normal repeat count.
 * "CMD:forward:hold" keeps moving until another command arrives
 *                    (the old Bluetooth sustained-move behaviour).
 */

uint16_t AllLed = 1;
uint16_t BreatheLed = 0;
uint16_t Sustainedmove = 0;

uint16_t Action_Mode = 0;
uint16_t SpeedDelay = 200;
uint16_t SwingDelay = 6;
uint16_t Face_Mode = 0;
uint8_t WeiBa = 0;

typedef struct {
    const char *name;
    uint8_t code;
    int8_t face;
    int8_t action;
    const char *cn;
} CmdDef;

static const CmdDef kCmds[] = {
    {"relax",       0x29, 0,  0, "放松趴下"},
    {"sit",         0x30, 1,  1, "蹲下"},
    {"stand",       0x31, 5,  2, "站立"},
    {"down",        0x32, 1,  3, "趴下"},
    {"forward",     0x33, 2,  4, "前进"},
    {"back",        0x34, 2,  5, "后退"},
    {"left",        0x35, 2,  6, "左转"},
    {"right",       0x36, 2,  7, "右转"},
    {"swing",       0x37, 4,  8, "摇摆"},
    {"speed_up",    0x38, -1, -1, "加速"},
    {"swing_up",    0x39, -1, -1, "摇摆加速"},
    {"tail",        0x40, 1,  9, "摇尾巴"},
    {"jump_forward",0x41, 2, 10, "向前跳"},
    {"jump_back",   0x42, 2, 11, "向后跳"},
    {"hello",       0x43, 6, 13, "打招呼"},
    {"led_on",      0x44, -1, -1, "开灯"},
    {"led_off",     0x45, -1, -1, "关灯"},
    {"breath_on",   0x46, -1, -1, "呼吸灯开"},
    {"breath_off",  0x47, -1, -1, "呼吸灯关"},
    {"stretch",     0x48, 6, 14, "伸懒腰"},
    {"leg_stretch", 0x49, 6, 15, "后腿拉伸"},
};
#define CMD_COUNT (sizeof(kCmds) / sizeof(kCmds[0]))

static void ESP_SendStr(const char *s)
{
    while (*s) {
        while (USART_GetFlagStatus(USART3, USART_FLAG_TXE) == RESET) { }
        USART_SendData(USART3, (uint8_t)*s++);
    }
}

static void ESP_ReportStatus(const char *name)
{
    ESP_SendStr("STATUS:");
    ESP_SendStr(name);
    ESP_SendStr("\n");
}

static void ApplyCommand(const CmdDef *c)
{
    if (strcmp(c->name, "speed_up") == 0) {
        if (SpeedDelay == 120) { Face_Mode = 3; Face_Config(); }
        if (SpeedDelay > 100) SpeedDelay -= 20;
        else { Face_Mode = 2; Face_Config(); SpeedDelay = 200; }
    } else if (strcmp(c->name, "swing_up") == 0) {
        if (SwingDelay == 4) { Face_Mode = 3; Face_Config(); }
        if (SwingDelay > 3) SwingDelay--;
        else { Face_Mode = 4; Face_Config(); SwingDelay = 9; }
    } else if (strcmp(c->name, "tail") == 0) {
        WeiBa = WeiBa ? 0 : 1;
        Face_Mode = 1; Face_Config(); Action_Mode = 9;
    } else if (strcmp(c->name, "led_on") == 0) {
        AllLed = 1;
    } else if (strcmp(c->name, "led_off") == 0) {
        AllLed = 0;
    } else if (strcmp(c->name, "breath_on") == 0) {
        BreatheLed = 1;
    } else if (strcmp(c->name, "breath_off") == 0) {
        BreatheLed = 0;
    } else {
        if (c->face >= 0) { Face_Mode = (uint16_t)c->face; Face_Config(); }
        if (c->action >= 0) Action_Mode = (uint16_t)c->action;
    }
    ESP_ReportStatus(c->name);
}

void ESPLink_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStructure;
    USART_InitTypeDef USART_InitStructure;
    NVIC_InitTypeDef NVIC_InitStructure;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB, ENABLE);
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_USART1, ENABLE);
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART3, ENABLE);

    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_9;
    GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &GPIO_InitStructure);
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_10;
    GPIO_Init(GPIOA, &GPIO_InitStructure);

    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_10;
    GPIO_Init(GPIOB, &GPIO_InitStructure);
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_11;
    GPIO_Init(GPIOB, &GPIO_InitStructure);

    USART_InitStructure.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
    USART_InitStructure.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;
    USART_InitStructure.USART_Parity = USART_Parity_No;
    USART_InitStructure.USART_StopBits = USART_StopBits_1;
    USART_InitStructure.USART_WordLength = USART_WordLength_8b;

    USART_InitStructure.USART_BaudRate = 9600;
    USART_Init(USART1, &USART_InitStructure);
    USART_InitStructure.USART_BaudRate = 115200;
    USART_Init(USART3, &USART_InitStructure);

    USART_ITConfig(USART1, USART_IT_RXNE, ENABLE);
    USART_ITConfig(USART3, USART_IT_RXNE, ENABLE);

    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
    NVIC_InitStructure.NVIC_IRQChannel = USART1_IRQn;
    NVIC_InitStructure.NVIC_IRQChannelCmd = ENABLE;
    NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority = 1;
    NVIC_InitStructure.NVIC_IRQChannelSubPriority = 1;
    NVIC_Init(&NVIC_InitStructure);
    NVIC_InitStructure.NVIC_IRQChannel = USART3_IRQn;
    NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority = 2;
    NVIC_Init(&NVIC_InitStructure);

    USART_Cmd(USART1, ENABLE);
    USART_Cmd(USART3, ENABLE);

    ESP_ReportStatus("online");
}

void USART1_IRQHandler(void)
{
    uint8_t code;
    uint16_t i;

    if (USART_GetITStatus(USART1, USART_IT_RXNE) != SET) return;
    code = (uint8_t)USART_ReceiveData(USART1);

    for (i = 0; i < CMD_COUNT; i++) {
        if (kCmds[i].code == code) {
            Sustainedmove = 0;
            ESP_SendStr("ASR:");
            ESP_SendStr(kCmds[i].cn);
            ESP_SendStr("\n");
            ApplyCommand(&kCmds[i]);
            return;
        }
    }
}

#define ESP_LINE_LEN 384
static char s_line[ESP_LINE_LEN];
static uint16_t s_len = 0;

static void ESP_HandleLine(char *line)
{
    uint16_t i;
    char *name;
    uint16_t hold = 0;

    if (strcmp(line, "PING") == 0) {
        ESP_ReportStatus("online");
        return;
    }
    if (strncmp(line, "TTS:", 4) == 0) {
        /* SU-03T1 only plays prompts configured in advance; it cannot
         * synthesise arbitrary text. Answer with hello face + wave.
         * Add a SYN6288/XFS5152 TTS module or swap in a CI-03T if
         * the speaker must read the reply aloud. */
        Sustainedmove = 0;
        Face_Mode = 6;
        Face_Config();
        Action_Mode = 13;
        ESP_ReportStatus("hello");
        return;
    }
    if (strncmp(line, "CMD:", 4) != 0) return;

    name = line + 4;
    i = (uint16_t)strlen(name);
    if (i > 5 && strcmp(name + i - 5, ":hold") == 0) {
        name[i - 5] = '\0';
        hold = 1;
    }
    for (i = 0; i < CMD_COUNT; i++) {
        if (strcmp(kCmds[i].name, name) == 0) {
            Sustainedmove = hold;
            ApplyCommand(&kCmds[i]);
            return;
        }
    }
    ESP_ReportStatus("unknown");
}

void USART3_IRQHandler(void)
{
    char ch;

    if (USART_GetFlagStatus(USART3, USART_FLAG_ORE) == SET) {
        (void)USART_ReceiveData(USART3);
        s_len = 0;
        return;
    }
    if (USART_GetITStatus(USART3, USART_IT_RXNE) != SET) return;
    ch = (char)USART_ReceiveData(USART3);

    if (ch == '\n' || ch == '\r') {
        if (s_len > 0) {
            s_line[s_len] = '\0';
            s_len = 0;
            ESP_HandleLine(s_line);
        }
    } else if (s_len < ESP_LINE_LEN - 1) {
        s_line[s_len++] = ch;
    } else {
        s_len = 0;
    }
}
