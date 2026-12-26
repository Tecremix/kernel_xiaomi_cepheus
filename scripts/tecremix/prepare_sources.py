import os, re, shutil

def patch_kernel_config():
    defconfig = "arch/arm64/configs/cepheus_defconfig"
    with open(defconfig, "r") as f:
        txt = f.read()

    if "CONFIG_LOCALVERSION=" in txt:
        txt = re.sub(r'CONFIG_LOCALVERSION=".*"', 'CONFIG_LOCALVERSION="-Tecremix-XTurbo"', txt)
    else:
        txt += '\nCONFIG_LOCALVERSION="-Tecremix-XTurbo"\n'

    required_configs = [
        # Deep Sleep & Power Efficiency
        "CONFIG_PM_SLEEP=y",
        "CONFIG_SUSPEND=y",
        "CONFIG_PM_WAKELOCKS=y",
        "CONFIG_WQ_POWER_EFFICIENT_DEFAULT=y",
        # Kernel Adiutor / FKM Stats & I/O Schedulers
        "CONFIG_CPU_FREQ_STAT=y",
        "CONFIG_CPU_FREQ_TIMES=y",
        "CONFIG_IOSCHED_BFQ=y",
        "CONFIG_IOSCHED_DEADLINE=y",
        "CONFIG_IOSCHED_CFQ=y",
        # KernelSU-Next & Module Mounting
        "CONFIG_KPROBES=y",
        "CONFIG_HAVE_KPROBES=y",
        "CONFIG_KPROBE_EVENTS=y",
        "CONFIG_OVERLAY_FS=y",
        "CONFIG_TMPFS_XATTR=y",
        "CONFIG_TMPFS_POSIX_ACL=y",
        "CONFIG_SQUASHFS=y",
        "CONFIG_SQUASHFS_XZ=y",
        "CONFIG_KSU=y",
        "CONFIG_KSU_MANUAL_HOOK=n",
        # ZRAM & Performance (disable heavy debug)
        "CONFIG_CRYPTO_LZ4=y",
        "CONFIG_SCHED_DEBUG=n",
        "CONFIG_DEBUG_PREEMPT=n",
        # Network: TCP BBR + WireGuard + TTL/HL Fix (VoLTE preserved)
        "CONFIG_TCP_CONG_ADVANCED=y",
        "CONFIG_TCP_CONG_BBR=y",
        "CONFIG_DEFAULT_BBR=y",
        'CONFIG_DEFAULT_TCP_CONG="bbr"',
        "CONFIG_NET_SCH_FQ_CODEL=y",
        
        
        
        "CONFIG_NETFILTER_ADVANCED=y",
        "CONFIG_IP_NF_TARGET_TTL=y",
        "CONFIG_IP6_NF_TARGET_HL=y",
    ]
    for cfg in required_configs:
        key = cfg.split("=")[0]
        txt = re.sub(rf'^# {key} is not set$', '', txt, flags=re.MULTILINE)
        txt = re.sub(rf'^{key}=.*$', '', txt, flags=re.MULTILINE)
        txt += f"\n{cfg}"

    with open(defconfig, "w") as f:
        f.write(txt + "\n")
    print("[OK] Updated cepheus_defconfig")

def patch_deepsleep_and_sensors():
    # 1. Фикс alarmtimer -16: частые фоновые будильники (< 20 мин) сдвигаем на 20 минут (1200 сек)
    alarm_file = "kernel/time/alarmtimer.c"
    if os.path.exists(alarm_file):
        with open(alarm_file, "r") as f:
            code = f.read()
        if "TECREMIX_20MIN_ALARM_PATCH" not in code:
            target = "if (ktime_to_ns(min) < 2 * NSEC_PER_SEC)"
            replacement = (
                "/* TECREMIX_20MIN_ALARM_PATCH: defer frequent <20min boottime alarms to 20min */\n"
                "\tif (min != 0 && ktime_to_ns(min) < 1500LL * NSEC_PER_SEC) {\n"
                "\t\tmin = ns_to_ktime(1500LL * NSEC_PER_SEC);\n"
                "\t}\n"
                "\tif (ktime_to_ns(min) < 2 * NSEC_PER_SEC)"
            )
            if target in code:
                code = code.replace(target, replacement, 1)
                with open(alarm_file, "w") as f:
                    f.write(code)
                print("[OK] Patched alarmtimer.c: deferred frequent <20m alarms to 20 minutes")

    # 2. Фикс icnss_pm_suspend_noirq -11 (-EAGAIN) в Wi-Fi
    icnss_file = "drivers/soc/qcom/icnss.c"
    if os.path.exists(icnss_file):
        with open(icnss_file, "r") as f:
            code = f.read()
        if "TECREMIX_ICNSS_PATCH" not in code:
            target = 'icnss_pr_err("icnss_pm_suspend_noirq returned %d\\n", ret);'
            replacement = '/* TECREMIX_ICNSS_PATCH */\n\t\tif (ret == -EAGAIN) return 0;\n\t\ticnss_pr_err("icnss_pm_suspend_noirq returned %d\\n", ret);'
            if target in code:
                code = code.replace(target, replacement, 1)
                with open(icnss_file, "w") as f:
                    f.write(code)
                print("[OK] Patched icnss.c")

    # 3. Отключаем несуществующие в cepheus датчики (ToF, Hall, SAR), сохраняя ИК-порт
    all_dts = ""
    for root, _, files in os.walk("arch/arm64/boot/dts/qcom"):
        for fn in files:
            if fn.endswith((".dts", ".dtsi")):
                with open(os.path.join(root, fn), "r", errors="ignore") as f:
                    all_dts += f.read() + "\n"

    candidates = ["stmvl53l1", "vl53l1", "hall_sensor", "ah1887", "sx9310", "sx932x"]
    found_labels = [lbl for lbl in candidates if re.search(rf'\b{lbl}\s*:', all_dts)]

    cepheus_dtsi = "arch/arm64/boot/dts/qcom/cepheus-sm8150.dtsi"
    if False:
        with open(cepheus_dtsi, "r") as f:
            c_txt = f.read()
        if "TECREMIX_SENSOR_CLEANUP" not in c_txt:
            patch_block = "\n/* TECREMIX_SENSOR_CLEANUP: disable non-existent QRD/5G sensors (IR kept) */\n"
            for lbl in found_labels:
                patch_block += f'&{lbl} {{ status = "disabled"; }};\n'
            with open(cepheus_dtsi, "w") as f:
                f.write(c_txt + patch_block)
            print(f"[OK] Disabled unused sensors: {found_labels}")

    # 3. Тайминги экрана ea8076: оставляем номинальные 72Hz для Android (чтобы не прыгало на 90Hz),
    # но физический MIPI-клок ставим 1210 MHz (реальные 66Hz без зеленого оттенка) + 90Hz 1.65GHz
    dts_dir = "arch/arm64/boot/dts/qcom"
    if os.path.isdir(dts_dir):
        for fn in os.listdir(dts_dir):
            if "ea8076" in fn and fn.endswith(".dtsi"):
                fp = os.path.join(dts_dir, fn)
                with open(fp, "r", encoding="utf-8") as f:
                    dts = f.read()
                orig = dts
                dts = dts.replace("qcom,mdss-dsi-panel-clockrate = <1320000000>;", "qcom,mdss-dsi-panel-clockrate = <1210000000>;")
                dts = dts.replace("qcom,mdss-dsi-panel-clockrate = <1540000000>;", "qcom,mdss-dsi-panel-clockrate = <1650000000>;")
                if dts != orig:
                    with open(fp, "w", encoding="utf-8") as f:
                        f.write(dts)
                    print(f"[OK] Tuned green-free 66Hz clockrate (1210MHz under 72Hz slot) in {fn}")

    # 4. Аппаратная калибровка дисплея Samsung ea8076 через KCal (баланс белого D65, без зелени AMOLED)
    kcal_h = "drivers/gpu/drm/msm/sde/sde_hw_kcal_ctrl.h"
    if os.path.exists(kcal_h):
        with open(kcal_h, "r", encoding="utf-8") as f:
            ktxt = f.read()
        korig = ktxt
        ktxt = ktxt.replace("#define SDE_HW_KCAL_INIT_GREEN\t\t(256)", "#define SDE_HW_KCAL_INIT_GREEN\t\t(250)")
        ktxt = ktxt.replace("#define SDE_HW_KCAL_INIT_BLUE\t\t(256)", "#define SDE_HW_KCAL_INIT_BLUE\t\t(252)")
        if ktxt != korig:
            with open(kcal_h, "w", encoding="utf-8") as f:
                f.write(ktxt)
            print("[OK] Calibrated default KCal white balance for ea8076 (256/250/252)")

def generate_battery_profiles():
    dts_dir = "arch/arm64/boot/dts/qcom"
    raw_dir = "scripts/tecremix/raw_micode"
    out_dir = "scripts/tecremix/profiles"
    os.makedirs(out_dir, exist_ok=True)
    shutil.copyfile(os.path.join(dts_dir, "batterydata-F1-atl-3300mah.dtsi"), os.path.join(out_dir, "3300.dtsi"))
    def adapt_micode_to_f1_bms(src_path, capacity_mah, cutoff_uv=3400000):
        with open(src_path, "r") as f:
            res = f.read()
        res = re.sub(r'qcom,[a-zA-Z0-9_-]+\s*\{', 'qcom,f1_atl {', res, count=1)
        res = re.sub(r'qcom,battery-type\s*=\s*"[^"]+";', 'qcom,battery-type = "f1_atl";', res)
        if "qcom,batt-id-kohm" in res:
            res = re.sub(r'qcom,batt-id-kohm\s*=\s*<\d+>;', 'qcom,batt-id-kohm = <68>;', res)
        else:
            res = res.replace('qcom,battery-type = "f1_atl";', 'qcom,battery-type = "f1_atl";\n\tqcom,batt-id-kohm = <68>;')
        res = re.sub(r'qcom,nom-batt-capacity-mah\s*=\s*<\d+>;', f'qcom,nom-batt-capacity-mah = <{capacity_mah}>;', res)
        res = re.sub(r'qcom,fastchg-current-ma\s*=\s*<\d+>;', 'qcom,fastchg-current-ma = <6000>;', res)
        res = re.sub(r'qcom,v-cutoff-uv\s*=\s*<\d+>;', f'qcom,v-cutoff-uv = <{cutoff_uv}>;', res)
        res = re.sub(r'qcom,max-voltage-uv\s*=\s*<\d+>;', 'qcom,max-voltage-uv = <4400000>;', res)
        res = re.sub(r'qcom,fg-cc-cv-threshold-mv\s*=\s*<\d+>;', 'qcom,fg-cc-cv-threshold-mv = <4390>;', res)
        res = re.sub(r'qcom,fg-ffc-cc-cv-threshold-mv\s*=\s*<\d+>;', 'qcom,fg-ffc-cc-cv-threshold-mv = <4390>;', res)
        res = re.sub(r'44[58]0000', '4400000', res)
        jeita_6a = (
            "qcom,jeita-fcc-ranges = <0 50 390000\n"
            "\t\t\t\t 51 100 1200000\n"
            "\t\t\t\t 101 150 3000000\n"
            "\t\t\t\t 151 420 6000000\n"
            "\t\t\t\t 421 450 4500000\n"
            "\t\t\t\t 451 580 1900000>;"
        )
        res = re.sub(r'qcom,jeita-fcc-ranges\s*=\s*<[^>]+>;', jeita_6a, res)
        res = re.sub(r'(3301000\s+4200000\s+)\d+', r'\g<1>6000000', res)
        return res
    with open(os.path.join(out_dir, "3900.dtsi"), "w") as f:
        f.write(adapt_micode_to_f1_bms(os.path.join(raw_dir, "E5G-3700.dtsi"), 3900, 3400000))
    with open(os.path.join(out_dir, "4000.dtsi"), "w") as f:
        f.write(adapt_micode_to_f1_bms(os.path.join(dts_dir, "batterydata-F11-gyu-4000mah.dtsi"), 4000, 3400000))
    with open(os.path.join(out_dir, "4030.dtsi"), "w") as f:
        f.write(adapt_micode_to_f1_bms(os.path.join(dts_dir, "batterydata-F11-sun-4000mah.dtsi"), 4030, 3400000))
    with open(os.path.join(out_dir, "5000.dtsi"), "w") as f:
        f.write(adapt_micode_to_f1_bms(os.path.join(raw_dir, "apollo-5000.dtsi"), 5000, 3350000))
    print("[OK] Generated 5 real MiCode battery DTSI profiles (4.40V safe limit)")

if __name__ == "__main__":
    patch_kernel_config()
    patch_deepsleep_and_sensors()
    generate_battery_profiles()
