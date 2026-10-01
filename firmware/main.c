#include "stm32f4xx_hal_msp.h"
#include "stm32f4xx_hal_gpio.h"
#include "stm32f4xx_hal_tim.h"
#include "stm32f4xx_hal_uart.h"
#include "stm32f4xx_hal_i2c.h"
#include "stm32f4xx_hal.h"

#include "leds.h"
#include "sw.h"
#include "lm75.h"

/*
   ============================================================
   MODE SELECTION

   ZIGBEE_TEST = 1  --> tester Zigbee sur UART1
   ZIGBEE_TEST = 0  --> code capteur TMG39931 envoyé par Zigbee UART1
   ============================================================
*/
#define ZIGBEE_TEST 0

/* ================= Handles ================= */

UART_HandleTypeDef huart2;   /* UART2 : ST-LINK / ancien debug */
UART_HandleTypeDef huart1;   /* UART1 : Zigbee / XBee */
I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim5;

/* ================= TMG39931 registers ================= */

/* IMPORTANT: 7-bit address. Do NOT shift. Your I2C driver shifts internally. */
#define TMG3993_ADDR       0x39 //addresse du capteur sur I2c

#define TMG3993_ENABLE     0x80 //pour demarrer le capteur
#define TMG3993_WTIME      0x83
#define TMG3993_PPULSE     0x8E
#define TMG3993_CONTROL    0x8F
#define TMG3993_CONFIG2    0x90
#define TMG3993_ID_REG     0x92 //id du registre
#define TMG3993_PDATA      0x9C

#define TMG3993_GPENTH     0xA0
#define TMG3993_GEXTH      0xA1
#define TMG3993_GCONF1     0xA2
#define TMG3993_GCONF2     0xA3
#define TMG3993_GOFFSET_U  0xA4
#define TMG3993_GOFFSET_D  0xA5
#define TMG3993_GPULSE     0xA6
#define TMG3993_GOFFSET_L  0xA7
#define TMG3993_GOFFSET_R  0xA9
#define TMG3993_GCONF3     0xAA
#define TMG3993_GCONF4     0xAB
#define TMG3993_GFLVL      0xAE
#define TMG3993_GSTATUS    0xAF

#define TMG3993_GFIFO_U    0xFC

/* Gesture sensitivity */
#define GESTURE_THRESHOLD  30

/* Separate I2C buffer */
static uint8_t i2c_buff[10];

/* ================= UART send functions ================= */


static void uart_send_char(char c)
{
    while ((huart2.Instance->SR & (1 << 7)) == 0)
    {
    }

    huart2.Instance->DR = c;
}

static void uart_send_string(const char *s)
{
    while (*s != '\0')
    {
        uart_send_char(*s);
        s++;
    }
}

static void uart_send_hex8(uint8_t value)
{
    const char hex[] = "0123456789ABCDEF";

    uart_send_char(hex[(value >> 4) & 0x0F]);
    uart_send_char(hex[value & 0x0F]);
}

/* ================= UART1 functions : Zigbee test ================= */

static void zigbee_send_char(char c)
{
    while ((huart1.Instance->SR & (1 << 7)) == 0)
    {
    }

    huart1.Instance->DR = c;
}

static void zigbee_send_string(const char *s)
{
    while (*s != '\0')
    {
        zigbee_send_char(*s);
        s++;
    }
}

static int zigbee_available(void)
{
    if ((huart1.Instance->SR & (1 << 5)) != 0)
    {
        return 1;
    }

    return 0;
}

static char zigbee_read_char(void)
{
    return (char)(huart1.Instance->DR & 0xFF);
}

/* ================= Utils ================= */

static int abs_int(int x)
{
    if (x < 0)
    {
        return -x;
    }

    return x;
}

/* ================= I2C register functions ================= */

static uint8_t tmg3993_read_reg(uint8_t reg)
{
    i2c_buff[0] = reg;

    HAL_I2C_Master_Transmit_Receive_IT(&hi2c1,
                                       TMG3993_ADDR,
                                       i2c_buff,
                                       1,
                                       1,
                                       0);

    return i2c_buff[0];
}

static void tmg3993_write_reg(uint8_t reg, uint8_t value)
{
    i2c_buff[0] = reg;
    i2c_buff[1] = value;

    HAL_I2C_Master_Transmit_IT(&hi2c1,
                               TMG3993_ADDR,
                               i2c_buff,
                               2,
                               0);
}

/* ================= Gesture init ================= */

static void tmg3993_init_gesture(void)
{
    /* Stop sensor before configuration */
    tmg3993_write_reg(TMG3993_ENABLE, 0x00);
    HAL_Delay(20);

    /*
       Basic proximity / IR configuration.
       Gesture depends on proximity, so PEN must be enabled later.
    */
    tmg3993_write_reg(TMG3993_WTIME,   0xFF); // pour le gerer temps entre les mesures
    tmg3993_write_reg(TMG3993_PPULSE,  0x89); //pour detecter le mouvement de la main
    tmg3993_write_reg(TMG3993_CONFIG2, 0x01);
    tmg3993_write_reg(TMG3993_CONTROL, 0x05);//pour le gain si gain augmente on peut avoir signal faible mais avec noise

    /*
       Gesture thresholds.
       Lower values make detection easier.
    */
    tmg3993_write_reg(TMG3993_GPENTH,  0x10);
    tmg3993_write_reg(TMG3993_GEXTH,   0x08);

    /*
       Gesture configuration.
    */
    tmg3993_write_reg(TMG3993_GCONF1,  0x40);
    tmg3993_write_reg(TMG3993_GCONF2,  0x66);

    /*
       Offsets = calibration.
       Start with 0.
    */
    tmg3993_write_reg(TMG3993_GOFFSET_U, 0x00);
    tmg3993_write_reg(TMG3993_GOFFSET_D, 0x00);
    tmg3993_write_reg(TMG3993_GOFFSET_L, 0x00);
    tmg3993_write_reg(TMG3993_GOFFSET_R, 0x00);

    tmg3993_write_reg(TMG3993_GPULSE,  0xC9);
    tmg3993_write_reg(TMG3993_GCONF3,  0x00);

    /*
       GCONF4 = 0x02 activates gesture mode.
    */
    tmg3993_write_reg(TMG3993_GCONF4,  0x02);

    /*
       ENABLE = 0x4D
       bit 0 = PON  : power ON
       bit 2 = PEN  : proximity enable
       bit 3 = WEN  : wait enable
       bit 6 = GEN  : gesture enable
    */
    tmg3993_write_reg(TMG3993_ENABLE,  0x4D);

    HAL_Delay(200);
}

/* ================= FIFO read ================= */

static void tmg3993_read_fifo_packet(uint8_t *u, uint8_t *d, uint8_t *l, uint8_t *r)
{
    i2c_buff[0] = TMG3993_GFIFO_U;

    HAL_I2C_Master_Transmit_Receive_IT(&hi2c1,
                                       TMG3993_ADDR,
                                       i2c_buff,
                                       1,
                                       4,
                                       0);

    *u = i2c_buff[0];
    *d = i2c_buff[1];
    *l = i2c_buff[2];
    *r = i2c_buff[3];
}

static int is_valid_packet(uint8_t u, uint8_t d, uint8_t l, uint8_t r)
{
    /*
       Ignore empty packet.
    */
    if (u == 0x00 && d == 0x00 && l == 0x00 && r == 0x00)
    {
        return 0;
    }


    if (u == 0xFF || d == 0xFF || l == 0xFF || r == 0xFF)
    {
        return 0;
    }


    if (u < 0x15 && d < 0x15 && l < 0x15 && r < 0x15)
    {
        return 0;
    }

    return 1;
}

static void refresh_gesture_mode(void)
{
    /*
       Refresh gesture mode to avoid old FIFO data.
    */
    tmg3993_write_reg(TMG3993_GCONF4, 0x00);
    HAL_Delay(30);
    tmg3993_write_reg(TMG3993_GCONF4, 0x02);
}

/* ================= Better gesture algorithm ================= */

/*
   Return:
   1 = valid direction detected and printed
   0 = unknown / no valid gesture, nothing printed
*/
static int detect_gesture_from_fifo(uint8_t gstatus, uint8_t gflvl_from_main, uint8_t pdata)
{
    uint8_t gflvl = gflvl_from_main;

    uint8_t u, d, l, r;

    uint8_t first_u = 0;
    uint8_t first_d = 0;
    uint8_t first_l = 0;
    uint8_t first_r = 0;

    uint8_t last_u = 0;
    uint8_t last_d = 0;
    uint8_t last_l = 0;
    uint8_t last_r = 0;

    int valid_count = 0;

    const char *dir = "UNKNOWN";

    if (gflvl == 0)
    {
        return 0;
    }

    if (gflvl > 32)
    {
        gflvl = 32;
    }

    /*
       Read all packets available in FIFO.
       We keep the first valid packet and the last valid packet.
    */
    for (uint8_t i = 0; i < gflvl; i++)
    {
        tmg3993_read_fifo_packet(&u, &d, &l, &r);

        if (is_valid_packet(u, d, l, r))
        {
            if (valid_count == 0)
            {
                first_u = u;
                first_d = d;
                first_l = l;
                first_r = r;
            }

            last_u = u;
            last_d = d;
            last_l = l;
            last_r = r;

            valid_count++;
        }
    }

    /*
       Need at least 2 clean packets to calculate movement.
    */
    if (valid_count < 2)
    {
        refresh_gesture_mode();
        return 0;
    }

    /*
       Compare beginning and end of the movement.
    */
    int first_ud = (int)first_u - (int)first_d;
    int last_ud  = (int)last_u  - (int)last_d;

    int first_lr = (int)first_l - (int)first_r;
    int last_lr  = (int)last_l  - (int)last_r;

    int delta_ud = last_ud - first_ud;
    int delta_lr = last_lr - first_lr;

    /*
       Threshold increased from 15 to 30.
       This avoids false directions when hand movement is not clear.
    */
    if (abs_int(delta_ud) > abs_int(delta_lr))
    {
        if (delta_ud > GESTURE_THRESHOLD)
        {
            dir = "UP";
        }
        else if (delta_ud < -GESTURE_THRESHOLD)
        {
            dir = "DOWN";
        }
    }
    else
    {
        if (delta_lr > GESTURE_THRESHOLD)
        {
            dir = "LEFT";
        }
        else if (delta_lr < -GESTURE_THRESHOLD)
        {
            dir = "RIGHT";
        }
    }

    /*
       If direction is UNKNOWN, do not print anything.
    */
    if (dir[0] == 'U' && dir[1] == 'N')
    {
        refresh_gesture_mode();
        return 0;
    }

    /*
       Print only valid gesture.
       This is what the IHM will receive.
    */
    uart_send_string("GSTATUS=0x");
    uart_send_hex8(gstatus);

    uart_send_string(" GFLVL=0x");
    uart_send_hex8(gflvl_from_main);

    uart_send_string(" PDATA=0x");
    uart_send_hex8(pdata);

    uart_send_string(" -> FIFO\r\n");

    uart_send_string("FIRST U=");
    uart_send_hex8(first_u);
    uart_send_string(" D=");
    uart_send_hex8(first_d);
    uart_send_string(" L=");
    uart_send_hex8(first_l);
    uart_send_string(" R=");
    uart_send_hex8(first_r);

    uart_send_string(" | LAST U=");
    uart_send_hex8(last_u);
    uart_send_string(" D=");
    uart_send_hex8(last_d);
    uart_send_string(" L=");
    uart_send_hex8(last_l);
    uart_send_string(" R=");
    uart_send_hex8(last_r);

    uart_send_string(" | DIR=");
    uart_send_string(dir);
    uart_send_string("\r\n");

    refresh_gesture_mode();

    return 1;
}

/* ================= Callbacks ================= */

void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
}

void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
}

/* ================= Main ================= */

int main(void)
{
    HAL_Init();
    HAL_MspInit();

    red_led(1);
    green_led(1);
    blue_led(1);

#if ZIGBEE_TEST

    /*
       ============================================================
       ZIGBEE TEST MODE

       This part tests UART1 with Zigbee / XBee.
       ============================================================
    */

    huart1.Instance          = USART1;
    huart1.Init.BaudRate     = 9600;
    huart1.Init.WordLength   = UART_WORDLENGTH_8B;
    huart1.Init.StopBits     = UART_STOPBITS_1;
    huart1.Init.Parity       = UART_PARITY_NONE;
    HAL_UART_Init(&huart1);

    zigbee_send_string("\r\n====================\r\n");
    zigbee_send_string("STM32 UART1 Zigbee Test\r\n");
    zigbee_send_string("====================\r\n");

    uint32_t counter = 0;

    while (1)
    {
        /*
           Test emission:
           STM32 sends a message every second through Zigbee.
        */
        zigbee_send_string("STM32 -> Zigbee : Hello ");
        zigbee_send_char('0' + (counter % 10));
        zigbee_send_string("\r\n");

        counter++;

        /*
           Test reception:
           If a character is received from Zigbee,
           STM32 sends it back as echo.
        */
        uint32_t t0 = HAL_GetTick();

        while ((HAL_GetTick() - t0) < 1000)
        {
            if (zigbee_available())
            {
                char c = zigbee_read_char();

                zigbee_send_string("RX from Zigbee = ");
                zigbee_send_char(c);
                zigbee_send_string("\r\n");
            }
        }
    }

#else

    /*
       ============================================================
       CAPTEUR TMG39931 + ENVOI PAR ZIGBEE

       TMG39931 works on I2C1.
       Results are sent on UART1 through Zigbee.

       PC side:
       Tera Term / IHM --> COM8
       Baudrate        --> 9600
       ============================================================
    */

    /* UART1 for Zigbee / IHM */
    huart1.Instance          = USART1;
    huart1.Init.BaudRate     = 9600;
    huart1.Init.WordLength   = UART_WORDLENGTH_8B;
    huart1.Init.StopBits     = UART_STOPBITS_1;
    huart1.Init.Parity       = UART_PARITY_NONE;
    HAL_UART_Init(&huart1);


    huart2.Instance          = USART2;
    huart2.Init.BaudRate     = 115200;
    huart2.Init.WordLength   = UART_WORDLENGTH_8B;
    huart2.Init.StopBits     = UART_STOPBITS_1;
    huart2.Init.Parity       = UART_PARITY_NONE;
    HAL_UART_Init(&huart2);

    /* I2C1 for TMG39931 */
    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 100000;
    HAL_I2C_Init(&hi2c1);

    uart_send_string("\r\n====================\r\n");
    uart_send_string("TMG39931 Gesture Test via Zigbee\r\n");
    uart_send_string("====================\r\n");

    /* Test ID */
    uart_send_string("Before ID\r\n");

    uint8_t id = tmg3993_read_reg(TMG3993_ID_REG);

    uart_send_string("After ID\r\n");
    uart_send_string("ID = 0x");
    uart_send_hex8(id);
    uart_send_string("\r\n");

    /* Init gesture */
    uart_send_string("Init gesture...\r\n");
    tmg3993_init_gesture();
    uart_send_string("Gesture init OK\r\n");

    /* Verify written registers */
    uint8_t enable = tmg3993_read_reg(TMG3993_ENABLE);
    uint8_t gconf4 = tmg3993_read_reg(TMG3993_GCONF4);
    uint8_t gpenth = tmg3993_read_reg(TMG3993_GPENTH);
    uint8_t gexth  = tmg3993_read_reg(TMG3993_GEXTH);

    uart_send_string("ENABLE = 0x");
    uart_send_hex8(enable);
    uart_send_string("\r\n");

    uart_send_string("GCONF4 = 0x");
    uart_send_hex8(gconf4);
    uart_send_string("\r\n");

    uart_send_string("GPENTH = 0x");
    uart_send_hex8(gpenth);
    uart_send_string("\r\n");

    uart_send_string("GEXTH = 0x");
    uart_send_hex8(gexth);
    uart_send_string("\r\n");

    while (1)
    {
        uint8_t gstatus = tmg3993_read_reg(TMG3993_GSTATUS);
        uint8_t gflvl   = tmg3993_read_reg(TMG3993_GFLVL);
        uint8_t pdata   = tmg3993_read_reg(TMG3993_PDATA);

        /*
           Print nothing if there is no gesture.
           The IHM stays clean.
        */
        if ((gstatus & 0x01) && (gflvl > 0))
        {
            detect_gesture_from_fifo(gstatus, gflvl, pdata);
            HAL_Delay(800);
        }
        else
        {
            HAL_Delay(250);
        }
    }

#endif

    return 0;
}
