idf_component_register(SRCS "main.c" "nav_core.c" "ble_link.c" "device.c" "ui.c" "buddy.c" "buddy_codec.c" "buddy_ui.c" "pad_input.c"
    "assets/buddy_sprites.c" "assets/ui_font.c" "assets/buddy_status.c" "assets/ui_digits.c" "assets/app_images.c"
    EMBED_FILES "buddy_sprites.bin"
    INCLUDE_DIRS "." "assets"
    REQUIRES bt nvs_flash esp_wifi esp_netif esp_event esp_timer json esp_driver_gpio)

target_compile_definitions(${COMPONENT_LIB} PRIVATE LV_LVGL_H_INCLUDE_SIMPLE)
