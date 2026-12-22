#ifndef __BLUE_TOOTH_H
#define __BLUE_TOOTH_H

extern uint16_t Action_Mode;
extern uint16_t Face_Mode;
extern uint16_t SpeedDelay;
extern uint16_t SwingDelay;
extern uint8_t WeiBa;
extern uint16_t AllLed;
extern uint16_t BreatheLed;
extern uint16_t Sustainedmove;

/* USART1 = SU-03T1 voice (9600), USART3 = ESP-01 bridge (115200) */
void ESPLink_Init(void);

#endif
