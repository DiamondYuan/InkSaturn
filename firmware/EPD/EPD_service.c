/* Copyright (c) 2012 Nordic Semiconductor. All Rights Reserved.
 *
 * The information contained herein is property of Nordic Semiconductor ASA.
 * Terms and conditions of usage are described in detail in NORDIC
 * SEMICONDUCTOR STANDARD SOFTWARE LICENSE AGREEMENT.
 *
 * Licensees are granted free, non-transferable use of the information. NO
 * WARRANTY of ANY KIND is provided. This heading must NOT be removed from
 * the file.
 *
 */

#include "EPD_service.h"

#include <string.h>

#include "app_scheduler.h"
#include "app_timer.h"
#include "ble_hci.h"
#include "ble_srv_common.h"
#include "main.h"
#include "nrf_sdh_soc.h"
#include "nrf_delay.h"
#include "nrf_gpio.h"
#include "nrf_log.h"
#include "nrf_pwr_mgmt.h"
#include "sdk_macros.h"

#if defined(S112)
#define EPD_CFG_52811 {0x14, 0x13, 0x06, 0x05, 0x04, 0x03, 0x02, 0x02, 0xFF, 0xFF, 0x07}
#define EPD_CFG_52810 {0x14, 0x13, 0x12, 0x11, 0x10, 0x0F, 0x0E, 0x02, 0xFF, 0x0D, 0x02}
#else
#define EPD_CFG_DEFAULT {0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x03, 0x09, 0x03}
// #define EPD_CFG_DEFAULT {0x05, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x01, 0x07}
#endif

#include "local213.h"
#include "ocrypto_hmac_sha256.h"
#include "ocrypto_constant_time.h"

#define PLANE 4000
#define NONCE 16
static struct {
    uint8_t nonce[NONCE];
    uint8_t pixels[2 * PLANE];
    uint8_t config[4];
} frame __attribute__((aligned(4)));
static uint8_t password[12], proof[16];
static const uint8_t *key;
static size_t key_len;
static volatile bool busy;
static bool challenged, valid;
static uint16_t owner;
static ble_epd_t *link;
static uint32_t session, job_session;

static void notify(const char *msg) {
    ble_epd_string_send(link, (uint8_t *)msg, strlen(msg));
}

// Physical panel history is independent of the BLE patch buffer.
static bool panel_mono;
static uint8_t commit_op;
// Preserve old black bytes while a verified frame is assembled. Reject
// overlapping/nonascending chunks, stale state, and changes to the red plane.
#define MAX_DIFF 400
#define MAX_PARTIAL_REFRESHES 5
static uint16_t changed_at[MAX_DIFF], changed, next_offset;
static uint8_t previous[MAX_DIFF], streak;
static bool eligible, used_lut;
static uint8_t lut_len;
// Volatile LUT RAM only. Never activate a test pattern. Reset before boot drawing.
static void probe_lut(epd_model_t *screen) {
    uint8_t buf[160];
    memset(buf, 0x55, sizeof(buf));
    EPD_WriteCmd(0x32);
    EPD_WriteData(buf, sizeof(buf));
    epd_read_register(0x33, buf, sizeof(buf));
    while (lut_len < sizeof(buf) && buf[lut_len] == 0x55) ++lut_len;
    screen->drv->init(screen);
}
static void track(unsigned off, const uint8_t *src, unsigned len) {
    if (!eligible) return;
    if (off < next_offset || off + len > PLANE) { eligible = false; return; }
    next_offset = off + len;
    for (unsigned i=0; i<len; i++) {
        if (src[i] == frame.pixels[off+i]) continue;
        if (changed == MAX_DIFF) { eligible = false; return; }
        changed_at[changed] = off+i;
        previous[changed++] = frame.pixels[off+i];
    }
}
static bool display(uint8_t op) {
    bool white_red = true;
    for (unsigned i = PLANE; i < sizeof(frame.pixels); ++i)
        if (frame.pixels[i] != 0xff) { white_red = false; break; }
    used_lut = lut_len == 153 && (op == 0x43 || op == 0x48 || op == 0x49) &&
               eligible && panel_mono && white_red && changed && streak < MAX_PARTIAL_REFRESHES;
    bool mono = panel_mono && white_red && op == 0x45;
    unsigned cursor = 0;
    uint8_t old[200];
    panel_mono = false;
    EPD_GPIO_Init();
    epd_model_t *screen = epd_init(SSD1619_420_BWR);
    if (op == 0) probe_lut(screen);
    for (unsigned layer = 0; layer < (mono ? 1u : 2u); ++layer) {
        for (unsigned pos = 0; pos < PLANE; pos += 200) {
            uint8_t *data = frame.pixels + layer * PLANE + pos;
            if (used_lut && layer == 1) {
                memcpy(old, frame.pixels + pos, sizeof(old));
                while (cursor < changed && changed_at[cursor] < pos + sizeof(old)) {
                    old[changed_at[cursor]-pos] = previous[cursor];
                    ++cursor;
                }
                data = old;
            }
            screen->drv->write_ram(screen, pos == 0, layer == 0, data, 200);
        }
    }
    // Normal updates use 20 frames. 0x48/49 are explicit short comparisons.
    uint8_t frames = op == 0x48 ? 10 : (op == 0x49 ? 15 : 20);
    epd_refresh_image(screen, mono, used_lut ? frames : 0);
    streak = used_lut ? streak + 1 : 0;
    bool ok = epd_busy_cycle_ok();
    screen->drv->sleep(screen);
    epd_rest(200);
    EPD_GPIO_Uninit();
    panel_mono = ok && white_red;
    return ok;
}

// Boot screen: black ID panel on the left, password as three rows of four.
#define PANEL_W 108
#define MARGIN_X 12
#define VERSION_X 70
#define VERSION_Y 10
#define ID_Y 28
#define PASSWORD_X 121
#define PASSWORD_Y 14

// Toggle, so the same artwork is black on white and white on the black panel.
static void pixel(unsigned x, unsigned y) {
    frame.pixels[(249-x)*16 + y/8] ^= 0x80 >> (y%8);
}

static void blit(const uint8_t *bits, unsigned w, unsigned h, unsigned left, unsigned top) {
    for (unsigned y = 0; y < h; ++y, bits += (w+7)/8)
        for (unsigned x = 0; x < w; ++x)
            if (bits[x/8] & (0x80 >> (x%8))) pixel(left + x, top + y);
}

static void draw_version(unsigned index, unsigned x) {
    blit(version_glyphs[index], VERSION_GLYPHS_W, VERSION_GLYPHS_H, x, VERSION_Y);
}

// Use the actual advertised suffix, including hex digits 0 and 1.
static void draw_device_id(void) {
    uint8_t name[20];
    uint16_t len = sizeof(name);
    if (sd_ble_gap_device_name_get(name, &len) != NRF_SUCCESS ||
        len < 4 || len > sizeof(name)) return;
    for (unsigned i = 0; i < 4; ++i) {
        const char *ch = strchr(alphabet, name[len - 4 + i]);
        if (!ch || !*ch) return;
        blit(glyphs[ch - alphabet], GLYPHS_W, GLYPHS_H, MARGIN_X - 1 + i*22, ID_Y);
    }
}

static void draw_boot_screen(void) {
    memset(frame.pixels, 0xff, sizeof(frame.pixels));
    for (unsigned x = 0; x < PANEL_W; ++x)
        for (unsigned y = 0; y < 122; ++y) pixel(x, y);
    blit(icon_bluetooth[0], ICON_BLUETOOTH_W, ICON_BLUETOOTH_H, MARGIN_X, 8);
    draw_device_id();
    blit(art_planet[0], ART_PLANET_W, ART_PLANET_H, 0, 58);
    // High and low nibble are major and minor: 0x30 is v3.0.
    draw_version(16, VERSION_X);
    draw_version(APP_VERSION >> 4, VERSION_X + 8);
    draw_version(17, VERSION_X + 14);
    draw_version(APP_VERSION & 15, VERSION_X + 20);
    blit(label_password[0], LABEL_PASSWORD_W, LABEL_PASSWORD_H, 231, 21);
    for (unsigned i = 0; i < sizeof(password); ++i)
        blit(glyphs[strchr(alphabet, password[i]) - alphabet], GLYPHS_W, GLYPHS_H,
             PASSWORD_X + (i%4)*26, PASSWORD_Y + (i/4)*35);
}

void epd_boot_screen(void) {
    uint8_t random[sizeof(password)];
    uint32_t rc;
    do {
        rc = sd_rand_application_vector_get(random, sizeof(random));
        if (rc == NRF_ERROR_SOC_RAND_NOT_ENOUGH_VALUES) nrf_delay_ms(5);
    } while (rc == NRF_ERROR_SOC_RAND_NOT_ENOUGH_VALUES);
    APP_ERROR_CHECK(rc);
    for (unsigned i = 0; i < sizeof(password); ++i)
        password[i] = alphabet[random[i] & 31];
    draw_boot_screen();
    display(0);
    // Never allow the password bitmap to become the base of a remote patch.
    memset(frame.pixels, 0xff, sizeof(frame.pixels));
    valid = false;
}

static bool matches(const uint8_t *secret, size_t len, size_t bytes, const uint8_t *tag) {
    uint8_t mac[32];
    ocrypto_hmac_sha256(mac, secret, len, (const uint8_t *)&frame, bytes);
    return ocrypto_constant_time_equal(mac, tag, 16);
}

// A challenge, CCCD write or version read must never renew the initial deadline.
APP_TIMER_DEF(connection_timer);
static volatile uint32_t activity_tick, idle_limit;
static volatile bool closing;

static void authenticated_activity(void) {
    activity_tick = app_timer_cnt_get();
    idle_limit = APP_TIMER_TICKS(30000);
}

static void check_connection(void *unused) {
    if (link->conn_handle == BLE_CONN_HANDLE_INVALID ||
        (busy && job_session == session)) return;
    if (app_timer_cnt_diff_compute(app_timer_cnt_get(), activity_tick) < idle_limit) return;
    closing = true;
    // Retried on the next tick if the stack is temporarily busy.
    (void)sd_ble_gap_disconnect(link->conn_handle, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
}

static void reject_password(void) {
    closing = true;
    notify("denied");
    // Let the notification reach the client before terminating the link.
    activity_tick = app_timer_cnt_get();
    idle_limit = APP_TIMER_TICKS(200);
}

// Two dedicated pages below the old configuration region. Write the header
// last so a reset during an update cannot publish a partial picture.
#define SAVER_MAGIC 0x53415637u
#define SAVER_PAGE 0x24000u
typedef struct {
    uint32_t magic, minutes, checksum;
    uint8_t pixels[2 * PLANE];
} saver_t;
static saver_t *const saver = (saver_t *)SAVER_PAGE;
_Static_assert(sizeof(saver_t) <= 8192, "Saver exceeds reserved flash");
static volatile int flash_result;
static bool armed;
static uint32_t last_refresh;

static void flash_event(uint32_t event, void *context) {
    if (event == NRF_EVT_FLASH_OPERATION_SUCCESS) flash_result = 1;
    if (event == NRF_EVT_FLASH_OPERATION_ERROR) flash_result = -1;
}
NRF_SDH_SOC_OBSERVER(saver_observer, 0, flash_event, NULL);

// Called only in main context. The interrupt-driven SoftDevice owns flash
// and the source buffer until its completion event arrives.
static bool flash_wait(uint32_t status) {
    if (status != NRF_SUCCESS) return false;
    while (!flash_result) nrf_delay_ms(1);
    __DMB();
    return flash_result == 1;
}

static uint32_t checksum(const uint8_t *data, uint32_t minutes) {
    uint32_t sum = minutes;
    for (unsigned i = 0; i < sizeof(frame.pixels); ++i)
        sum = (sum ^ data[i]) * 16777619u;
    return sum;
}

static bool save_saver(uint32_t minutes) {
    uint32_t header[] = {SAVER_MAGIC, minutes, checksum(frame.pixels, minutes)};
    armed = false;
    flash_result = 0;
    if (!flash_wait(sd_flash_page_erase(SAVER_PAGE / 4096))) return false;
    flash_result = 0;
    if (!flash_wait(sd_flash_page_erase(SAVER_PAGE / 4096 + 1))) return false;
    if (!minutes) return true;
    for (unsigned i = 0; i < sizeof(frame.pixels); i += 400) {
        flash_result = 0;
        if (!flash_wait(sd_flash_write((uint32_t *)(saver->pixels+i),
                                       (const uint32_t *)(frame.pixels+i), 100))) return false;
    }
    flash_result = 0;
    if (!flash_wait(sd_flash_write((uint32_t *)SAVER_PAGE, header, 3))) return false;
    return saver->magic == SAVER_MAGIC && saver->minutes == minutes &&
           checksum(saver->pixels, minutes) == saver->checksum;
}

static void arm_saver(void) {
    last_refresh = timestamp();
    armed = saver->magic == SAVER_MAGIC && saver->minutes && saver->minutes <= 525600;
}

void epd_saver_poll(void) {
    // The firmware clock advances in ten-second steps. Round up to avoid
    // firing before the configured interval has actually passed.
    if (!armed || busy || timestamp() - last_refresh < saver->minutes * 60 + 10) return;
    if (link->conn_handle != BLE_CONN_HANDLE_INVALID) return;
    busy = true;
    if (link->conn_handle == BLE_CONN_HANDLE_INVALID) {
        armed = false;
        if (checksum(saver->pixels, saver->minutes) == saver->checksum) {
            valid = false; // Next login must rebuild the dashboard from white.
            memcpy(frame.pixels, saver->pixels, sizeof(frame.pixels));
            display(0x44);
        }
    }
    busy = false;
}

// Run slow SPI, BUSY and HMAC operations outside the SoftDevice observer.
static void commit(void *unused, uint16_t size) {
    const char *result = "bad-frame";
    if (commit_op == 0x4b) {
        valid = false;
        uint32_t minutes = frame.config[1] | (frame.config[2]<<8) | (frame.config[3]<<16);
        if (minutes <= 525600 && matches(key, key_len, sizeof(frame), proof)) {
            result = save_saver(minutes) ? "saved" : "flash-error";
            arm_saver();
        }
    } else if (matches(key, key_len, NONCE + sizeof(frame.pixels), proof)) {
        used_lut = false;
        valid = (valid && commit_op != 0x44) || display(commit_op);
        if (valid) arm_saver();
        result = valid ? (used_lut && commit_op != 0x43 ? "lut" : "done") : "busy-error";
    }
    key = NULL;
    if (job_session == session && owner == link->conn_handle) {
        authenticated_activity();
        notify(result);
    }
    busy = false;
}

APP_TIMER_DEF(dfu_timer);
static volatile uint16_t dfu_conn = BLE_CONN_HANDLE_INVALID;

static void expire_dfu(void *unused) {
    dfu_conn = BLE_CONN_HANDLE_INVALID;
}

bool epd_take_dfu_grant(uint16_t conn) {
    bool allowed = conn != BLE_CONN_HANDLE_INVALID && conn == dfu_conn &&
                   link && conn == link->conn_handle && !busy && !closing;
    expire_dfu(NULL);
    return allowed;
}

static bool dfu_matches(const uint8_t *secret, size_t len, const uint8_t *tag) {
    uint8_t msg[NONCE + 3], mac[32];
    memcpy(msg, frame.nonce, NONCE);
    memcpy(msg + NONCE, "DFU", 3);
    ocrypto_hmac_sha256(mac, secret, len, msg, sizeof(msg));
    return ocrypto_constant_time_equal(mac, tag, 16);
}

static void epd_service_on_write(ble_epd_t *s, uint8_t *p, uint16_t n) {
    if (closing || !n || !s->is_notification_enabled) return;
    if (busy) { notify("busy"); return; }
    expire_dfu(NULL);
    if (p[0] == 0x40 && n == 1) {
        key = NULL;
        challenged = sd_rand_application_vector_get(frame.nonce, NONCE) == NRF_SUCCESS;
        if (!challenged) { notify("retry"); return; }
        ble_epd_string_send(s, frame.nonce, NONCE);
    } else if (p[0] == 0x46 && n == 17 && challenged) {
        challenged = false;
        key = NULL;
        bool ok = dfu_matches(password, sizeof(password), p+1);
#ifdef DEVICE_DEBUG_KEY
        ok |= dfu_matches(debug_key, sizeof(debug_key), p+1);
#endif
        if (!ok) { reject_password(); return; }
        if (app_timer_stop(dfu_timer) != NRF_SUCCESS ||
            app_timer_start(dfu_timer, APP_TIMER_TICKS(10000), NULL) != NRF_SUCCESS) {
            notify("retry");
            return;
        }
        authenticated_activity();
        dfu_conn = s->conn_handle;
        notify("dfu-ready");
    } else if (p[0] == 0x41 && n == 17 && challenged) {
        challenged = false;
        if (matches(password, sizeof(password), NONCE, p+1)) {
            key = password;
            key_len = sizeof(password);
        }
#ifdef DEVICE_DEBUG_KEY
        else if (matches(debug_key, sizeof(debug_key), NONCE, p+1)) {
            key = debug_key;
            key_len = sizeof(debug_key);
        }
#endif
        if (!key) { reject_password(); return; }
        authenticated_activity();
        eligible = valid && panel_mono;
        changed = next_offset = 0;
        if (!valid) memset(frame.pixels, 0xff, sizeof(frame.pixels));
        notify(valid ? "patch" : "blank");
    } else if (key && p[0] == 0x4a && n == 1) {
        uint8_t reply[] = {0x4a, lut_len};
        ble_epd_string_send(s, reply, sizeof(reply));
    } else if (key && p[0] == 0x47 && n == 1) {
        uint16_t mv = EPD_ReadVoltage();
        uint8_t reply[] = {0x47, (uint8_t)mv, (uint8_t)(mv >> 8)};
        authenticated_activity();
        ble_epd_string_send(s, reply, sizeof(reply));
    } else if (key && p[0] == 0x42 && n >= 4) {
        unsigned offset = p[1] | (p[2]<<8);
        if (offset + n - 3 > sizeof(frame.pixels)) { key = NULL; notify("range"); return; }
        authenticated_activity();
        track(offset, p+3, n-3);
        valid = false;
        memcpy(frame.pixels + offset, p+3, n-3);
    } else if (key && ((((p[0] >= 0x43 && p[0] <= 0x45) || (p[0] >= 0x48 && p[0] <= 0x49)) && n == 17) ||
                       (p[0] == 0x4b && n == 20))) {
        authenticated_activity();
        commit_op = p[0];
        if (commit_op == 0x4b) memcpy(frame.config, p, 4);
        memcpy(proof, p+n-sizeof(proof), sizeof(proof));
        busy = true;
        owner = s->conn_handle;
        job_session = session;
        if (app_sched_event_put(NULL, 0, commit) != NRF_SUCCESS) {
            key = NULL;
            busy = false;
            notify("retry");
        }
    }
}

static void on_connect(ble_epd_t *s, ble_evt_t *evt) {
    expire_dfu(NULL);
    ++session;
    closing = false;
    activity_tick = app_timer_cnt_get();
    idle_limit = APP_TIMER_TICKS(10000);
    s->conn_handle = evt->evt.gap_evt.conn_handle;
    if (app_timer_start(connection_timer, APP_TIMER_TICKS(100), NULL) != NRF_SUCCESS) {
        closing = true;
        (void)sd_ble_gap_disconnect(s->conn_handle, BLE_HCI_REMOTE_USER_TERMINATED_CONNECTION);
    }
    s->is_notification_enabled = challenged = false;
    if (!busy) key = NULL;
}

static void on_disconnect(ble_epd_t *s, ble_evt_t *evt) {
    expire_dfu(NULL);
    ++session;
    s->conn_handle = BLE_CONN_HANDLE_INVALID;
    (void)app_timer_stop(connection_timer);
    s->is_notification_enabled = challenged = false;
    if (!busy) key = NULL;
}

/**@brief Function for handling the @ref BLE_GATTS_EVT_WRITE event from the S110 SoftDevice.
 *
 * @param[in] p_epd     EPD Service structure.
 * @param[in] p_ble_evt Pointer to the event received from BLE stack.
 */
static void on_write(ble_epd_t* p_epd, ble_evt_t* p_ble_evt) {
    ble_gatts_evt_write_t* p_evt_write = &p_ble_evt->evt.gatts_evt.params.write;

    if ((p_evt_write->handle == p_epd->char_handles.cccd_handle) && (p_evt_write->len == 2)) {
        if (ble_srv_is_notification_enabled(p_evt_write->data)) {
            NRF_LOG_DEBUG("notification enabled\n");
            p_epd->is_notification_enabled = true;
            static uint16_t length = sizeof(epd_config_t);
            NRF_LOG_DEBUG("send epd config\n");
            uint32_t err_code = ble_epd_string_send(p_epd, (uint8_t*)&p_epd->config, length);
            if (err_code != NRF_ERROR_INVALID_STATE) APP_ERROR_CHECK(err_code);
        } else {
            p_epd->is_notification_enabled = false;
        }
    } else if (p_evt_write->handle == p_epd->char_handles.value_handle) {
        epd_service_on_write(p_epd, p_evt_write->data, p_evt_write->len);
    } else {
        // Do Nothing. This event is not relevant for this service.
    }
}

#if defined(S112)
void ble_epd_evt_handler(ble_evt_t const* p_ble_evt, void* p_context) {
    if (p_context == NULL || p_ble_evt == NULL) return;

    ble_epd_t* p_epd = (ble_epd_t*)p_context;
    ble_epd_on_ble_evt(p_epd, (ble_evt_t*)p_ble_evt);
}
#endif

void ble_epd_on_ble_evt(ble_epd_t* p_epd, ble_evt_t* p_ble_evt) {
    if ((p_epd == NULL) || (p_ble_evt == NULL)) {
        return;
    }

    switch (p_ble_evt->header.evt_id) {
        case BLE_GAP_EVT_CONNECTED:
            on_connect(p_epd, p_ble_evt);
            break;

        case BLE_GAP_EVT_DISCONNECTED:
            on_disconnect(p_epd, p_ble_evt);
            break;

        case BLE_GATTS_EVT_WRITE:
            on_write(p_epd, p_ble_evt);
            break;

        default:
            // No implementation needed.
            break;
    }
}

static uint32_t epd_service_init(ble_epd_t* p_epd) {
    ble_uuid_t ble_uuid = {0};
    ble_uuid128_t base_uuid = BLE_UUID_EPD_SVC_BASE;
    ble_add_char_params_t add_char_params;
    uint8_t app_version = APP_VERSION;

    VERIFY_SUCCESS(sd_ble_uuid_vs_add(&base_uuid, &ble_uuid.type));

    ble_uuid.type = ble_uuid.type;
    ble_uuid.uuid = BLE_UUID_EPD_SVC;
    VERIFY_SUCCESS(sd_ble_gatts_service_add(BLE_GATTS_SRVC_TYPE_PRIMARY, &ble_uuid, &p_epd->service_handle));

    memset(&add_char_params, 0, sizeof(add_char_params));
    add_char_params.uuid = BLE_UUID_EPD_CHAR;
    add_char_params.uuid_type = ble_uuid.type;
    add_char_params.max_len = BLE_EPD_MAX_DATA_LEN;
    add_char_params.init_len = sizeof(uint8_t);
    add_char_params.is_var_len = true;
    add_char_params.char_props.notify = 1;
    add_char_params.char_props.write = 1;
    add_char_params.char_props.write_wo_resp = 1;
    add_char_params.read_access = SEC_OPEN;
    add_char_params.write_access = SEC_OPEN;
    add_char_params.cccd_write_access = SEC_OPEN;

    VERIFY_SUCCESS(characteristic_add(p_epd->service_handle, &add_char_params, &p_epd->char_handles));

    memset(&add_char_params, 0, sizeof(add_char_params));
    add_char_params.uuid = BLE_UUID_APP_VER;
    add_char_params.uuid_type = ble_uuid.type;
    add_char_params.max_len = sizeof(uint8_t);
    add_char_params.init_len = sizeof(uint8_t);
    add_char_params.p_init_value = &app_version;
    add_char_params.char_props.read = 1;
    add_char_params.read_access = SEC_OPEN;

    return characteristic_add(p_epd->service_handle, &add_char_params, &p_epd->app_ver_handles);
}

void ble_epd_sleep_prepare(ble_epd_t* p_epd) {
    // Turn off led
    EPD_LED_OFF();
    // Prepare wakeup pin
    if (p_epd->config.wakeup_pin != 0xFF) {
        nrf_gpio_cfg_sense_input(p_epd->config.wakeup_pin, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_SENSE_HIGH);
    }
}

uint32_t ble_epd_init(ble_epd_t* p_epd) {
    if (p_epd == NULL) return NRF_ERROR_NULL;

    // Initialize the service structure.
    p_epd->max_data_len = BLE_EPD_MAX_DATA_LEN;
    p_epd->conn_handle = BLE_CONN_HANDLE_INVALID;
    p_epd->is_notification_enabled = false;

    const uint8_t pins[] = EPD_CFG_52811;
    memcpy(&p_epd->config, pins, sizeof(pins));
    p_epd->config.display_mode = MODE_PICTURE;
    APP_ERROR_CHECK(app_timer_create(&connection_timer, APP_TIMER_MODE_REPEATED, check_connection));
    APP_ERROR_CHECK(app_timer_create(&dfu_timer, APP_TIMER_MODE_SINGLE_SHOT, expire_dfu));
    link = p_epd;
    // load config
    EPD_GPIO_Load(&p_epd->config);

    // blink LED on start
    EPD_LED_BLINK();

    // Add the service.
    return epd_service_init(p_epd);
}

uint32_t ble_epd_string_send(ble_epd_t* p_epd, uint8_t* p_string, uint16_t length) {
    if ((p_epd->conn_handle == BLE_CONN_HANDLE_INVALID) || (!p_epd->is_notification_enabled))
        return NRF_ERROR_INVALID_STATE;
    if (length > p_epd->max_data_len) return NRF_ERROR_INVALID_PARAM;

    ble_gatts_hvx_params_t hvx_params;

    memset(&hvx_params, 0, sizeof(hvx_params));

    hvx_params.handle = p_epd->char_handles.value_handle;
    hvx_params.p_data = p_string;
    hvx_params.p_len = &length;
    hvx_params.type = BLE_GATT_HVX_NOTIFICATION;

    return sd_ble_gatts_hvx(p_epd->conn_handle, &hvx_params);
}
