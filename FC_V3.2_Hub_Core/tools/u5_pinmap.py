"""STM32U575VITx (LQFP-100) pin map for the V3.2 hub core, checked against ST's STM32_open_pin_data.

Source: github.com/STMicroelectronics/STM32_open_pin_data mcu/STM32U575VITx.xml (fetched 2026-11-17).
Checks: every peripheral signal exists on its pin, no pin used twice, interrupt inputs on distinct EXTI
lines, no UCPD1 CC / dead-battery pin (PA15, PB15, PB5, PB14), boot/debug pins kept.
Usage: u5_pinmap.py <STM32U575VITx.xml> [out.csv]   (import MAP for the schematic script)
"""
import re
import sys

# net -> (pin, function); function is an ST signal name, or GPIO_OUT / GPIO_IN / EXTI for plain I/O
MAP = {
    # LoRa1121F33 (LR1121, variant E) on SPI1 (radio-stick V3 heritage pins). The E28 SPI2 block and the
    # E22 RXEN/TXEN pins are freed: PA2, PD1, PD3, PD4, PD6, PD7, PD8, PD9, PD10, PD11.
    "SPI0_SCK": ("PA5", "SPI1_SCK"), "SPI0_MISO": ("PA6", "SPI1_MISO"), "SPI0_MOSI": ("PA7", "SPI1_MOSI"),
    "SPI0_CS0": ("PC4", "GPIO_OUT"), "RF1_RST": ("PE3", "GPIO_OUT"), "RF1_IO0": ("PC5", "EXTI"),
    "RF1_IO1": ("PB0", "EXTI"), "RF_CE": ("PA3", "GPIO_OUT"),
    # SD NAND U2 on SDMMC1, 4-bit
    "SDMMC1_D0": ("PC8", "SDMMC1_D0"), "SDMMC1_D1": ("PC9", "SDMMC1_D1"), "SDMMC1_D2": ("PC10", "SDMMC1_D2"),
    "SDMMC1_D3": ("PC11", "SDMMC1_D3"), "SDMMC1_CK": ("PC12", "SDMMC1_CK"), "SDMMC1_CMD": ("PD2", "SDMMC1_CMD"),
    # 8 MB PSRAM on OCTOSPI1 (quad, memory-mapped)
    "OSPI_CLK": ("PE10", "OCTOSPIM_P1_CLK"), "OSPI_NCS": ("PE11", "OCTOSPIM_P1_NCS"),
    "OSPI_IO0": ("PE12", "OCTOSPIM_P1_IO0"), "OSPI_IO1": ("PE13", "OCTOSPIM_P1_IO1"),
    "OSPI_IO2": ("PE14", "OCTOSPIM_P1_IO2"), "OSPI_IO3": ("PE15", "OCTOSPIM_P1_IO3"),
    # I2C: bus 0 (TCA9548A mux, faces, battery) on I2C1; bus 1 (IMU, magnetometer, RTC) on I2C3
    "SCL0": ("PB6", "I2C1_SCL"), "SDA0": ("PB7", "I2C1_SDA"),
    "SCL1": ("PC0", "I2C3_SCL"), "SDA1": ("PC1", "I2C3_SDA"),
    # UARTs: console/debug USART1 (radio-stick heritage), payload J18 UART4
    "TX0": ("PA9", "USART1_TX"), "RX0": ("PA10", "USART1_RX"),
    "TX1": ("PA0", "UART4_TX"), "RX1": ("PA1", "UART4_RX"),
    # USB FS, debug, boot
    "USB_DM": ("PA11", "USB_OTG_FS_DM"), "USB_DP": ("PA12", "USB_OTG_FS_DP"),
    "SWDIO": ("PA13", "DEBUG_JTMS-SWDIO"), "SWCLK": ("PA14", "DEBUG_JTCK-SWCLK"),
    # control lines (former RP2350 GPIO and MCP23017 nets)
    "RTC_INT": ("PB1", "EXTI"), "~{CHARGE}": ("PC13", "EXTI"), "WDT_WDI": ("PE2", "GPIO_OUT"),
    "~{MUX_RESET}": ("PB12", "GPIO_OUT"), "FIRE_DEPLOY1_A": ("PE4", "GPIO_OUT"), "FIRE_DEPLOY1_B": ("PE5", "GPIO_OUT"),
    "FIRE_DEPLOY2_B": ("PE6", "GPIO_OUT"), "FACE0_ENABLE": ("PE7", "GPIO_OUT"), "FACE1_ENABLE": ("PE8", "GPIO_OUT"),
    "FACE2_ENABLE": ("PE9", "GPIO_OUT"), "FACE3_ENABLE": ("PD12", "GPIO_OUT"), "FACE4_ENABLE": ("PD13", "GPIO_OUT"),
    "FACE5_ENABLE": ("PD14", "GPIO_OUT"), "ENABLE_Heater": ("PD15", "GPIO_OUT"),
    "PAYLOAD_PWR_ENABLE": ("PC6", "GPIO_OUT"), "PAYLOAD_BATT_ENABLE": ("PC7", "GPIO_OUT"),
    # spares on test points: FDCAN1 for a future Hamilton CAN transceiver, two flexible pins
    "FDCAN1_RX": ("PB8", "FDCAN1_RX"), "FDCAN1_TX": ("PB9", "FDCAN1_TX"),
    "SPARE_PA4": ("PA4", "GPIO_IN"), "~{CHG_INT}": ("PB10", "EXTI"),   # BQ25798 INT (charger cut-over)
    # load switch option A: e-fuse current monitors on ADC1 and the wired-OR e-fuse fault line
    "ILM_ARM": ("PA2", "ADC1_IN7"), "ILM_HEATER": ("PC2", "ADC1_IN3"), "ILM_PAYBATT": ("PC3", "ADC1_IN4"),
    "~{EFUSE_FLT}": ("PD3", "EXTI"),
}
FIXED = {"PH0-OSC_IN (PH0)": "HSE_IN", "PH1-OSC_OUT (PH1)": "HSE_OUT", "PC14-OSC32_IN (PC14)": "LSE_IN",
         "PC15-OSC32_OUT (PC15)": "LSE_OUT"}
AVOID = {"PA15", "PB15", "PB5", "PB14"}


def load(xml):
    t = open(xml).read()
    pins = {}
    for m in re.finditer(r'<Pin Name="([^"]+)" Position="(\d+)" Type="([^"]+)"[^>]*?(?:/>|>(.*?)</Pin>)', t, re.S):
        name, pos, typ, body = m.groups()
        pins[name.split(" ")[0].split("-")[0]] = (int(pos), typ, re.findall(r'<Signal[^>]*? Name="([^"]+)"', body or ""), name)
    return pins


def check(pins):
    errs, used, exti = [], {}, {}
    for net, (pin, fn) in MAP.items():
        if pin not in pins:
            errs.append(f"{net}: no pin {pin}")
            continue
        if pin in used:
            errs.append(f"{pin} used by {used[pin]} and {net}")
        used[pin] = net
        if pin in AVOID:
            errs.append(f"{net} on UCPD pin {pin}")
        if fn.startswith("GPIO") or fn == "EXTI":
            if not any(s.startswith("GPIO") for s in pins[pin][2]):
                errs.append(f"{net}: {pin} has no GPIO")
            if fn == "EXTI":
                line = int(re.sub(r"\D", "", pin))
                if line in exti:
                    errs.append(f"EXTI{line} shared by {exti[line]} and {net}")
                exti[line] = net
        elif fn not in pins[pin][2]:
            errs.append(f"{net}: {fn} not on {pin}")
    return errs, used


if __name__ == "__main__":
    pins = load(sys.argv[1])
    errs, used = check(pins)
    io = [p for p, v in pins.items() if v[1] == "I/O"]
    free = sorted((p for p in io if p not in used and p not in ("PH3", "PC14", "PC15", "PH0", "PH1", "PB3")), key=lambda p: pins[p][0])
    print("\n".join(errs) or "PIN MAP OK")
    print(f"{len(MAP)} nets on {len(used)} pins; {len(io)} I/O on the package; unused: {' '.join(free)}")
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w") as f:
            f.write("pin,position,net,function\n")
            for net, (pin, fn) in sorted(MAP.items(), key=lambda kv: pins[kv[1][0]][0]):
                f.write(f"{pin},{pins[pin][0]},{net},{fn}\n")
    sys.exit(1 if errs else 0)
