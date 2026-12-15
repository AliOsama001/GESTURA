idf_component_register(
    SRCS
        "main.cpp"
        "drivers/motors/motors.cpp"
        "drivers/ultrasonic/ultrasonic.cpp"
        "drivers/ir/ir.cpp"
        "drivers/lcd/lcd.cpp"
        "net/link/link.cpp"
        "net/web_server/web_server.cpp"
        "modes/optical/mode_optical.cpp"
        "modes/hand/mode_hand.cpp"
        "modes/web/mode_web.cpp"
    INCLUDE_DIRS
        "."
    EMBED_FILES "web/index.html"
)
