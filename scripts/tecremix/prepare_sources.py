import os, re, shutil

def patch_kernel_name():
    defconfig = "arch/arm64/configs/cepheus_defconfig"
    with open(defconfig, "r") as f:
        txt = f.read()
    if "CONFIG_LOCALVERSION=" in txt:
        txt = re.sub(r'CONFIG_LOCALVERSION=".*"', 'CONFIG_LOCALVERSION="-Tecremix-XTurbo"', txt)
    else:
        txt += '\nCONFIG_LOCALVERSION="-Tecremix-XTurbo"\n'
    # Включаем чистую оптимизацию Deep Sleep и поддержку KernelSU/HyperOS
    for cfg in [
        "CONFIG_PM_SLEEP=y",
        "CONFIG_SUSPEND=y",
        "CONFIG_PM_WAKELOCKS=y",
    ]:
        if cfg.split("=")[0] not in txt:
            txt += f"{cfg}\n"
    with open(defconfig, "w") as f:
        f.write(txt)
    print("[OK] Kernel name set to -Tecremix-XTurbo")

def patch_deepsleep_kernel():
    # 1. Фикс alarmtimer -16 (-EBUSY): разрешаем сон, если ближайший будильник дальше 15 сек (защита от hvdcp_opti)
    alarm_file = "kernel/time/alarmtimer.c"
    if os.path.exists(alarm_file):
        with open(alarm_file, "r") as f:
            code = f.read()
        if "TECREMIX_DEEPSLEEP_PATCH" not in code:
            target = "if (ktime_to_ns(min) < 2 * NSEC_PER_SEC)"
            replacement = "/* TECREMIX_DEEPSLEEP_PATCH */\n\tif (ktime_to_ns(min) < 15 * NSEC_PER_SEC)"
            if target in code:
                code = code.replace(target, replacement, 1)
                with open(alarm_file, "w") as f:
                    f.write(code)
                print("[OK] Patched alarmtimer.c against -16 (-EBUSY) hvdcp_opti wakes")

    # 2. Фикс icnss_pm_suspend_noirq -11 (-EAGAIN): мягкий сброс ложного busy при уходе Wi-Fi в сон
    icnss_file = "drivers/soc/qcom/icnss.c"
    if os.path.exists(icnss_file):
        with open(icnss_file, "r") as f:
            code = f.read()
        if "TECREMIX_ICNSS_PATCH" not in code:
            target = "icnss_pr_err(\"icnss_pm_suspend_noirq returned %d\\n\", ret);"
            replacement = "/* TECREMIX_ICNSS_PATCH */\n\t\tif (ret == -EAGAIN) return 0;\n\t\ticnss_pr_err(\"icnss_pm_suspend_noirq returned %d\\n\", ret);"
            if target in code:
                code = code.replace(target, replacement, 1)
                with open(icnss_file, "w") as f:
                    f.write(code)
                print("[OK] Patched icnss.c against -11 suspend abort")

def generate_battery_profiles():
    dts_dir = "arch/arm64/boot/dts/qcom"
    f1_orig = os.path.join(dts_dir, "batterydata-F1-atl-3300mah.dtsi")
    f11_orig = os.path.join(dts_dir, "batterydata-F11-gyu-4000mah.dtsi")
    out_dir = "scripts/tecremix/profiles"
    os.makedirs(out_dir, exist_ok=True)

    # Сохраняем оригинал F1 (3300 mAh Stock)
    shutil.copyfile(f1_orig, os.path.join(out_dir, "3300.dtsi"))

    with open(f1_orig, "r") as f:
        f1_txt = f.read()

    # Читаем заводской профиль F11 (Mi 9 Lite 4000mAh BM4F) с реальными кривыми разряда
    with open(f11_orig, "r") as f:
        f11_txt = f.read()

    # Адаптируем F11 под имя узла и ID родной BMS от Mi 9 (68 кОм), сохраняя все реальные кривые разряда F11!
    def adapt_f11_to_f1_bms(src_txt, capacity_mah, fastchg_ma=6000, cutoff_uv=3400000):
        # Меняем имя узла на qcom,f1_atl и ID на 68 кОм, чтобы родная плата BMS Mi 9 всегда узнавала банку
        res = re.sub(r'qcom,[a-zA-Z0-9_-]+\s*\{', 'qcom,f1_atl {', src_txt, count=1)
        res = re.sub(r'qcom,battery-type\s*=\s*"[^"]+";', 'qcom,battery-type = "f1_atl";', res)
        if "qcom,batt-id-kohm" in res:
            res = re.sub(r'qcom,batt-id-kohm\s*=\s*<\d+>;', 'qcom,batt-id-kohm = <68>;', res)
        else:
            res = res.replace('qcom,battery-type = "f1_atl";', 'qcom,battery-type = "f1_atl";\n\tqcom,batt-id-kohm = <68>;')

        # Ставим честную ёмкость и повышенный ток 6000 мА (6А) ТОЛЬКО для быстрой зарядки (QC/PD) в зоне 15..42C
        res = re.sub(r'qcom,nom-batt-capacity-mah\s*=\s*<\d+>;', f'qcom,nom-batt-capacity-mah = <{capacity_mah}>;', res)
        res = re.sub(r'qcom,fastchg-current-ma\s*=\s*<\d+>;', f'qcom,fastchg-current-ma = <{fastchg_ma}>;', res)
        res = re.sub(r'qcom,v-cutoff-uv\s*=\s*<\d+>;', f'qcom,v-cutoff-uv = <{cutoff_uv}>;', res)

        # Обновляем JEITA-зону 15.1°C - 42.0°C на 6000000 мкА (6А), сохраняя защиту от перегрева выше 42°C
        jeita_6a = (
            "qcom,jeita-fcc-ranges = <0 50 390000\n"
            "\t\t\t\t 51 100 1200000\n"
            "\t\t\t\t 101 150 3000000\n"
            "\t\t\t\t 151 420 6000000\n"
            "\t\t\t\t 421 450 4500000\n"
            "\t\t\t\t 451 580 1900000>;"
        )
        res = re.sub(r'qcom,jeita-fcc-ranges\s*=\s*<[^>]+>;', jeita_6a, res)

        # Обновляем верхний шаг step-chg-ranges до 6000000 мкА (6А) до 4.20V
        res = re.sub(r'(3301000\s+4200000\s+)\d+', r'\g<1>6000000', res)
        return res

    # Профиль 4000 мАч (Заводская кривая разряда F11 Mi 9 Lite + 6A QC)
    with open(os.path.join(out_dir, "4000.dtsi"), "w") as f:
        f.write(adapt_f11_to_f1_bms(f11_txt, 4000, 6000, 3400000))

    # Профиль 4030 мАч (Приоритетный: заводская кривая BM4F F11 + 4030mAh + 6A QC + BMS 68kOhm)
    with open(os.path.join(out_dir, "4030.dtsi"), "w") as f:
        f.write(adapt_f11_to_f1_bms(f11_txt, 4030, 6000, 3400000))

    # Профиль 5000 мАч (На базе кривой F11 + 5000mAh + отсечка 3.35V + 6A QC)
    with open(os.path.join(out_dir, "5000.dtsi"), "w") as f:
        f.write(adapt_f11_to_f1_bms(f11_txt, 5000, 6000, 3350000))

    # Профиль 3900 мАч (На базе кривой F1-atl + 3900mAh + 6A QC)
    f1_3900 = re.sub(r'qcom,nom-batt-capacity-mah\s*=\s*<\d+>;', 'qcom,nom-batt-capacity-mah = <3900>;', f1_txt)
    f1_3900 = re.sub(r'qcom,fastchg-current-ma\s*=\s*<\d+>;', 'qcom,fastchg-current-ma = <6000>;', f1_3900)
    f1_3900 = re.sub(r'(3301000\s+4200000\s+)\d+', r'\g<1>6000000', f1_3900)
    with open(os.path.join(out_dir, "3900.dtsi"), "w") as f:
        f.write(f1_3900)

    print("[OK] Generated 5 battery DTSI profiles (3300, 3900, 4000, 4030, 5000) with real F11/F1 curves & 6A QC")

if __name__ == "__main__":
    patch_kernel_name()
    patch_deepsleep_kernel()
    generate_battery_profiles()
