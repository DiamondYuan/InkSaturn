#include "EPD_driver.h"

#include "app_error.h"
#include "nrf_drv_gpiote.h"
#include "app_timer.h"
#include "nrf_soc.h"
#include "nrf_drv_spi.h"

#define ARRAY_SIZE(arr) (sizeof(arr) / sizeof((arr)[0]))
#define BUFFER_SIZE 128

extern void app_feed_wdt(void);  // Feed the watchdog timer (main.c)

// GPIO Pins
static uint32_t EPD_MOSI_PIN = 5;
static uint32_t EPD_SCLK_PIN = 8;
static uint32_t EPD_CS_PIN = 9;
static uint32_t EPD_DC_PIN = 10;
static uint32_t EPD_RST_PIN = 11;
static uint32_t EPD_BUSY_PIN = 12;
static uint32_t EPD_BS_PIN = 13;
static uint32_t EPD_EN_PIN = 0xFF;
static uint32_t EPD_LED_PIN = 0xFF;

#define SPI_INSTANCE 0                                               /**< SPI instance index. */
static const nrf_drv_spi_t spi = NRF_DRV_SPI_INSTANCE(SPI_INSTANCE); /**< SPI instance. */

#if defined(S112)
#define HAL_SPI_INSTANCE spi.u.spi.p_reg
#else
#define HAL_SPI_INSTANCE spi.p_registers
nrf_gpio_pin_dir_t nrf_gpio_pin_dir_get(uint32_t pin) {
    NRF_GPIO_Type* reg = nrf_gpio_pin_port_decode(&pin);
    return (nrf_gpio_pin_dir_t)((reg->PIN_CNF[pin] & GPIO_PIN_CNF_DIR_Msk) >> GPIO_PIN_CNF_DIR_Pos);
}
#endif

// Arduino like function wrappers
void pinMode(uint32_t pin, uint32_t mode) {
    switch (mode) {
        case INPUT:
            nrf_gpio_cfg_input(pin, NRF_GPIO_PIN_NOPULL);
            break;
        case INPUT_PULLUP:
            nrf_gpio_cfg_input(pin, NRF_GPIO_PIN_PULLUP);
            break;
        case INPUT_PULLDOWN:
            nrf_gpio_cfg_input(pin, NRF_GPIO_PIN_PULLDOWN);
            break;
        case OUTPUT:
            nrf_gpio_cfg_output(pin);
            break;
        case DEFAULT:
        default:
            nrf_gpio_cfg_default(pin);
            break;
    }
}

// GPIO
static uint16_t m_driver_refs = 0;

void EPD_GPIO_Load(epd_config_t* cfg) {
    if (cfg == NULL) return;
    EPD_MOSI_PIN = cfg->mosi_pin;
    EPD_SCLK_PIN = cfg->sclk_pin;
    EPD_CS_PIN = cfg->cs_pin;
    EPD_DC_PIN = cfg->dc_pin;
    EPD_RST_PIN = cfg->rst_pin;
    EPD_BUSY_PIN = cfg->busy_pin;
    EPD_BS_PIN = cfg->bs_pin;
    EPD_EN_PIN = cfg->en_pin;
    EPD_LED_PIN = cfg->led_pin;
}

void EPD_GPIO_Init(void) {
    if (m_driver_refs++ > 0) return;

    pinMode(EPD_DC_PIN, OUTPUT);
    pinMode(EPD_RST_PIN, OUTPUT);
    pinMode(EPD_BUSY_PIN, INPUT);

    nrf_drv_spi_config_t spi_config = NRF_DRV_SPI_DEFAULT_CONFIG;
    spi_config.sck_pin = EPD_SCLK_PIN;
    spi_config.mosi_pin = EPD_MOSI_PIN;
    spi_config.ss_pin = EPD_CS_PIN;
#if defined(S112)
    APP_ERROR_CHECK(nrf_drv_spi_init(&spi, &spi_config, NULL, NULL));
#else
    APP_ERROR_CHECK(nrf_drv_spi_init(&spi, &spi_config, NULL));
#endif

    if (EPD_BS_PIN != 0xFF) {
        pinMode(EPD_BS_PIN, OUTPUT);
        digitalWrite(EPD_BS_PIN, LOW);
    }
    if (EPD_EN_PIN != 0xFF) {
        pinMode(EPD_EN_PIN, OUTPUT);
        digitalWrite(EPD_EN_PIN, HIGH);
    }

    digitalWrite(EPD_DC_PIN, LOW);
    digitalWrite(EPD_RST_PIN, HIGH);

    if (EPD_LED_PIN != 0xFF) pinMode(EPD_LED_PIN, OUTPUT);

    EPD_LED_ON();
}

void EPD_GPIO_Uninit(void) {
    if (--m_driver_refs > 0) return;

    EPD_LED_OFF();

    nrf_drv_spi_uninit(&spi);

    digitalWrite(EPD_DC_PIN, LOW);
    digitalWrite(EPD_CS_PIN, LOW);
    digitalWrite(EPD_RST_PIN, LOW);
    if (EPD_EN_PIN != 0xFF) digitalWrite(EPD_EN_PIN, LOW);

    // reset pin state
    pinMode(EPD_MOSI_PIN, DEFAULT);
    pinMode(EPD_SCLK_PIN, DEFAULT);
    pinMode(EPD_CS_PIN, DEFAULT);
    pinMode(EPD_DC_PIN, DEFAULT);
    pinMode(EPD_RST_PIN, DEFAULT);
    pinMode(EPD_BUSY_PIN, DEFAULT);
    pinMode(EPD_BS_PIN, DEFAULT);
    pinMode(EPD_EN_PIN, DEFAULT);
    if (EPD_LED_PIN != 0xff) pinMode(EPD_LED_PIN, DEFAULT);
}

// SPI
void EPD_SPI_Write(uint8_t* value, uint8_t len) {
    nrf_gpio_pin_dir_t dir = nrf_gpio_pin_dir_get(EPD_MOSI_PIN);
    if (dir != NRF_GPIO_PIN_DIR_OUTPUT) {
        pinMode(EPD_MOSI_PIN, OUTPUT);
        nrf_spi_pins_set(HAL_SPI_INSTANCE, EPD_SCLK_PIN, EPD_MOSI_PIN, NRF_SPI_PIN_NOT_CONNECTED);
    }
    APP_ERROR_CHECK(nrf_drv_spi_transfer(&spi, value, len, NULL, 0));
}

void EPD_SPI_Read(uint8_t* value, uint8_t len) {
    nrf_gpio_pin_dir_t dir = nrf_gpio_pin_dir_get(EPD_MOSI_PIN);
    if (dir != NRF_GPIO_PIN_DIR_INPUT) {
        pinMode(EPD_MOSI_PIN, INPUT);
        nrf_spi_pins_set(HAL_SPI_INSTANCE, EPD_SCLK_PIN, NRF_SPI_PIN_NOT_CONNECTED, EPD_MOSI_PIN);
    }
    APP_ERROR_CHECK(nrf_drv_spi_transfer(&spi, NULL, 0, value, len));
}

// Half-duplex register read. Keep CS asserted across the turnaround.
void epd_read_register(uint8_t cmd, uint8_t *buf, unsigned count) {
    nrf_spi_disable(HAL_SPI_INSTANCE);
    digitalWrite(EPD_SCLK_PIN, HIGH);
    digitalWrite(EPD_DC_PIN, LOW);
    digitalWrite(EPD_CS_PIN, LOW);
    for (unsigned bit=0; bit<8; ++bit) {
        digitalWrite(EPD_SCLK_PIN, LOW);
        digitalWrite(EPD_MOSI_PIN, (cmd & 128) != 0);
        nrf_delay_us(1);
        digitalWrite(EPD_SCLK_PIN, HIGH);
        nrf_delay_us(1);
        cmd <<= 1;
    }
    pinMode(EPD_MOSI_PIN, INPUT);
    digitalWrite(EPD_DC_PIN, HIGH);
    for (unsigned j=0; j<count; ++j) {
        uint8_t v = 0;
        for (unsigned bit=0; bit<8; ++bit) {
            digitalWrite(EPD_SCLK_PIN, LOW);
            nrf_delay_us(1);
            digitalWrite(EPD_SCLK_PIN, HIGH);
            nrf_delay_us(1);
            v = (v << 1) | (digitalRead(EPD_MOSI_PIN) != 0);
        }
        buf[j] = v;
    }
    digitalWrite(EPD_CS_PIN, HIGH);
    digitalWrite(EPD_SCLK_PIN, LOW);
    pinMode(EPD_MOSI_PIN, OUTPUT);
    nrf_spi_enable(HAL_SPI_INSTANCE);
}

// EPD
void EPD_WriteCmd(uint8_t cmd) {
    digitalWrite(EPD_DC_PIN, LOW);
    EPD_SPI_Write(&cmd, 1);
}

void EPD_WriteData(uint8_t* value, uint8_t len) {
    digitalWrite(EPD_DC_PIN, HIGH);
    EPD_SPI_Write(value, len);
}

void EPD_ReadData(uint8_t* value, uint8_t len) {
    digitalWrite(EPD_DC_PIN, HIGH);
    EPD_SPI_Read(value, len);
}

void EPD_WriteByte(uint8_t value) {
    digitalWrite(EPD_DC_PIN, HIGH);
    EPD_SPI_Write(&value, 1);
}

uint8_t EPD_ReadByte(void) {
    uint8_t value;
    digitalWrite(EPD_DC_PIN, HIGH);
    EPD_SPI_Read(&value, 1);
    return value;
}

void EPD_FillRAM(uint8_t cmd, uint8_t value, uint32_t len) {
    uint8_t buffer[BUFFER_SIZE];
    for (uint8_t i = 0; i < BUFFER_SIZE; i++) buffer[i] = value;

    EPD_WriteCmd(cmd);
    uint16_t remaining = len;
    while (remaining > 0) {
        uint16_t chunk_size = (remaining > BUFFER_SIZE) ? BUFFER_SIZE : remaining;
        EPD_WriteData(buffer, chunk_size);
        remaining -= chunk_size;
    }
}

void EPD_Reset(bool status, uint16_t duration) {
    digitalWrite(EPD_RST_PIN, status);
    delay(duration);
    digitalWrite(EPD_RST_PIN, status ? LOW : HIGH);
    delay(duration);
    digitalWrite(EPD_RST_PIN, status);
    delay(duration);
}

bool EPD_ReadBusy(void) { return digitalRead(EPD_BUSY_PIN); }

// Main context only. GPIO edges wake the CPU; RTC bounds the wait even
// if BUSY sticks. Check elapsed time on every wake, including BLE events.
APP_TIMER_DEF(rest_timer);
static bool timer_ready;
static void rest_wake(void *ctx) { (void)ctx; }
static void busy_edge(nrf_drv_gpiote_pin_t pin, nrf_gpiote_polarity_t edge) {
    (void)pin;
    (void)edge;
}

static void rest_until(uint16_t ms, bool watch, bool level) {
    if (!ms) return;
    if (!timer_ready)
        timer_ready = app_timer_create(&rest_timer, APP_TIMER_MODE_SINGLE_SHOT, rest_wake) == NRF_SUCCESS;
    uint32_t start = app_timer_cnt_get();
    uint32_t ticks = APP_TIMER_TICKS(ms);
    bool armed = timer_ready && app_timer_start(rest_timer, ticks, NULL) == NRF_SUCCESS;
    while ((!watch || EPD_ReadBusy() == level) &&
           app_timer_cnt_diff_compute(app_timer_cnt_get(), start) < ticks) {
        app_feed_wdt();
        if (!armed || sd_app_evt_wait() != NRF_SUCCESS) delay(1);
    }
    if (armed) (void)app_timer_stop(rest_timer);
}

void epd_rest(uint16_t ms) { rest_until(ms, false, false); }

void EPD_WaitBusy(bool status, uint16_t timeout) {
    if (EPD_ReadBusy() != status) return;
    nrf_drv_gpiote_in_config_t cfg = GPIOTE_CONFIG_IN_SENSE_TOGGLE(false);
    if ((nrf_drv_gpiote_is_init() || nrf_drv_gpiote_init() == NRF_SUCCESS) &&
        nrf_drv_gpiote_in_init(EPD_BUSY_PIN, &cfg, busy_edge) == NRF_SUCCESS) {
        nrf_drv_gpiote_in_event_enable(EPD_BUSY_PIN, true);
        rest_until(timeout, true, status);
        nrf_drv_gpiote_in_event_disable(EPD_BUSY_PIN);
        nrf_drv_gpiote_in_uninit(EPD_BUSY_PIN);
        pinMode(EPD_BUSY_PIN, INPUT);
    } else {
        while (timeout-- && EPD_ReadBusy() == status) {
            app_feed_wdt();
            delay(1);
        }
    }
}

void EPD_LED_ON(void) {
    if (EPD_LED_PIN != 0xFF) digitalWrite(EPD_LED_PIN, LOW);
}

void EPD_LED_OFF(void) {
    if (EPD_LED_PIN != 0xFF) digitalWrite(EPD_LED_PIN, HIGH);
}

void EPD_LED_Toggle(void) {
    if (EPD_LED_PIN != 0xFF) nrf_gpio_pin_toggle(EPD_LED_PIN);
}

void EPD_LED_BLINK(void) {
    if (EPD_LED_PIN != 0xFF) {
        pinMode(EPD_LED_PIN, OUTPUT);
        digitalWrite(EPD_LED_PIN, LOW);
        delay(100);
        digitalWrite(EPD_LED_PIN, HIGH);
        delay(100);
        if (EPD_LED_PIN != 0xff) pinMode(EPD_LED_PIN, DEFAULT);
    }
}

static bool adc_event(volatile uint32_t *event) {
    for (unsigned i = 0; i < 500; ++i) {
        if (*event) return true;
        nrf_delay_us(1);
    }
    return false;
}

uint16_t EPD_ReadVoltage(void) {
#if defined(S112)
    static volatile int16_t value __attribute__((aligned(4)));
    value = 0;
    NRF_SAADC->EVENTS_STARTED = 0;
    NRF_SAADC->EVENTS_END = 0;
    NRF_SAADC->EVENTS_STOPPED = 0;
    NRF_SAADC->RESOLUTION = SAADC_RESOLUTION_VAL_10bit;
    NRF_SAADC->ENABLE = (SAADC_ENABLE_ENABLE_Enabled << SAADC_ENABLE_ENABLE_Pos);
    NRF_SAADC->CH[0].CONFIG =
        ((SAADC_CH_CONFIG_RESP_Bypass << SAADC_CH_CONFIG_RESP_Pos) & SAADC_CH_CONFIG_RESP_Msk) |
        ((SAADC_CH_CONFIG_RESP_Bypass << SAADC_CH_CONFIG_RESN_Pos) & SAADC_CH_CONFIG_RESN_Msk) |
        ((SAADC_CH_CONFIG_GAIN_Gain1_6 << SAADC_CH_CONFIG_GAIN_Pos) & SAADC_CH_CONFIG_GAIN_Msk) |
        ((SAADC_CH_CONFIG_REFSEL_Internal << SAADC_CH_CONFIG_REFSEL_Pos) & SAADC_CH_CONFIG_REFSEL_Msk) |
        ((SAADC_CH_CONFIG_TACQ_3us << SAADC_CH_CONFIG_TACQ_Pos) & SAADC_CH_CONFIG_TACQ_Msk) |
        ((SAADC_CH_CONFIG_MODE_SE << SAADC_CH_CONFIG_MODE_Pos) & SAADC_CH_CONFIG_MODE_Msk);
    NRF_SAADC->CH[0].PSELN = SAADC_CH_PSELN_PSELN_NC;
    NRF_SAADC->CH[0].PSELP = SAADC_CH_PSELP_PSELP_VDD;
    NRF_SAADC->RESULT.PTR = (uint32_t)&value;
    NRF_SAADC->RESULT.MAXCNT = 1;
    NRF_SAADC->TASKS_START = 0x01UL;
    bool ok = adc_event(&NRF_SAADC->EVENTS_STARTED);
    if (ok) {
        NRF_SAADC->TASKS_SAMPLE = 1;
        ok = adc_event(&NRF_SAADC->EVENTS_END);
    }
    NRF_SAADC->TASKS_STOP = 1;
    if (!adc_event(&NRF_SAADC->EVENTS_STOPPED) || !ok || value < 0) value = 0;
    NRF_SAADC->CH[0].PSELP = SAADC_CH_PSELP_PSELP_NC;
    NRF_SAADC->ENABLE = (SAADC_ENABLE_ENABLE_Disabled << SAADC_ENABLE_ENABLE_Pos);
#else
    NRF_ADC->ENABLE = 1;
    NRF_ADC->CONFIG = (ADC_CONFIG_RES_10bit << ADC_CONFIG_RES_Pos) |
                      (ADC_CONFIG_INPSEL_SupplyOneThirdPrescaling << ADC_CONFIG_INPSEL_Pos) |
                      (ADC_CONFIG_REFSEL_VBG << ADC_CONFIG_REFSEL_Pos) |
                      (ADC_CONFIG_PSEL_Disabled << ADC_CONFIG_PSEL_Pos) |
                      (ADC_CONFIG_EXTREFSEL_None << ADC_CONFIG_EXTREFSEL_Pos);
    NRF_ADC->TASKS_START = 1;
    while (!NRF_ADC->EVENTS_END);
    NRF_ADC->EVENTS_END = 0;
    uint16_t value = NRF_ADC->RESULT;
    NRF_ADC->TASKS_STOP = 1;
    NRF_ADC->ENABLE = 0;
#endif
    EPD_DEBUG("ADC value: %d", value);
    return (value * 3600) / (1 << 10);
}

// EPD models
extern epd_model_t epd_uc8176_420_bw;
extern epd_model_t epd_uc8176_420_bwr;
extern epd_model_t epd_uc8159_583_bw;
extern epd_model_t epd_uc8159_583_bwr;
extern epd_model_t epd_uc8159_750_bw;
extern epd_model_t epd_uc8159_750_bwr;
extern epd_model_t epd_uc8179_583_bw;
extern epd_model_t epd_uc8179_583_bwr;
extern epd_model_t epd_uc8179_750_bw;
extern epd_model_t epd_uc8179_750_bwr;
extern epd_model_t epd_ssd1619_420_bwr;
extern epd_model_t epd_ssd1619_420_bw;
extern epd_model_t epd_ssd1677_750_bwr;
extern epd_model_t epd_ssd1677_750_bw;
extern epd_model_t epd_jd79668_420_bwry;
extern epd_model_t epd_jd79665_750_bwry;
extern epd_model_t epd_jd79665_583_bwry;

epd_model_t* epd_init(epd_model_id_t id) {
    epd_model_t *epd = &epd_ssd1619_420_bwr;
    epd->drv->init(epd);
    return epd;
}
