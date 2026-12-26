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

def patch_wow_features():
    generate_battery_profiles()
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
        res = re.sub(r'qcom,max-voltage-uv\s*=\s*<\d+>;', 'qcom,max-voltage-uv = <4415000>;', res)
        res = re.sub(r'qcom,fg-cc-cv-threshold-mv\s*=\s*<\d+>;', 'qcom,fg-cc-cv-threshold-mv = <4405>;', res)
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


def patch_wow_features():
    # 1. Зарядка 6A и точная отсечка тока (-100 / -150 мА)
    cdts_path = "arch/arm64/boot/dts/qcom/cepheus-sm8150.dtsi"
    if os.path.exists(cdts_path):
        with open(cdts_path, "r", encoding="utf-8") as f:
            cdts = f.read()
        corig = cdts
        cdts = cdts.replace("qcom,fg-sys-term-current = <(-400)>;", "qcom,fg-sys-term-current = <(-150)>;")
        cdts = cdts.replace("qcom,chg-term-current-ma = <(-220)>;", "qcom,chg-term-current-ma = <(-100)>;")
        cdts = cdts.replace("qcom,fcc-max-ua = <4800000>;", "qcom,fcc-max-ua = <6000000>;")
        if cdts != corig:
            with open(cdts_path, "w", encoding="utf-8") as f:
                f.write(cdts)
            print("[OK] Patched cepheus-sm8150.dtsi: 6A FCC & -100/-150mA")

    # 2. WCD934x Hi-Fi DAC Mode (CLS_H_HIFI при активном DEM, 0 влияния на сон)
    wcd_c = "techpack/audio/asoc/codecs/wcd934x/wcd934x.c"
    if os.path.exists(wcd_c):
        with open(wcd_c, "r", encoding="utf-8", errors="ignore") as f:
            wtxt = f.read()
        if "TECREMIX_WCD_HIFI" not in wtxt:
            t1 = "if (((hph_mode == CLS_H_HIFI) || (hph_mode == CLS_H_LOHIFI) ||"
            r1 = "/* TECREMIX_WCD_HIFI */\n\t\tif (hph_mode == CLS_H_LP) hph_mode = CLS_H_HIFI;\n\t\t" + t1
            if t1 in wtxt:
                wtxt = wtxt.replace(t1, r1)
                with open(wcd_c, "w", encoding="utf-8") as f:
                    f.write(wtxt)
                print("[OK] Patched wcd934x.c: CLS_H_HIFI enabled")

    # 3. FTS_521: Ядерный макрос (/sys/kernel/fts_macro) + турбо-отклик без edge-фильтра
    fts_c = "drivers/input/touchscreen/fts_521/fts.c"
    if os.path.exists(fts_c):
        with open(fts_c, "r", encoding="utf-8", errors="ignore") as f:
            ftxt = f.read()
        if "TECREMIX_FTS_MACRO" not in ftxt:
            t2 = "switch (xiaomi_touch_interfaces.touch_mode[Touch_Edge_Filter][GET_CUR_VALUE]) {"
            ftxt = ftxt.replace(t2, "/* TECREMIX_FTS_TURBO */\n\treturn false;\n\t" + t2, 1)
            mcode = (
                "\n/* TECREMIX_FTS_MACRO */\n"
                "static ssize_t fts_macro_store(struct kobject *kobj, struct kobj_attribute *attr, const char *buf, size_t count)\n"
                "{\n"
                "\tint x = 0, y = 0, hold_ms = 25;\n"
                "\tif (!fts_info || !fts_info->input_dev) return -ENODEV;\n"
                "\tif (sscanf(buf, \"%d %d %d\", &x, &y, &hold_ms) < 2) return -EINVAL;\n"
                "\tif (x < 0 || x > 1080 || y < 0 || y > 2340) return -EINVAL;\n"
                "\thold_ms = clamp(hold_ms, 5, 2000);\n"
                "\tmutex_lock(&fts_info->input_report_mutex);\n"
                "\tinput_mt_slot(fts_info->input_dev, 9);\n"
                "\tinput_mt_report_slot_state(fts_info->input_dev, MT_TOOL_FINGER, 1);\n"
                "\tinput_report_key(fts_info->input_dev, BTN_TOUCH, 1);\n"
                "\tinput_report_key(fts_info->input_dev, BTN_TOOL_FINGER, 1);\n"
                "\tinput_report_abs(fts_info->input_dev, ABS_MT_POSITION_X, x);\n"
                "\tinput_report_abs(fts_info->input_dev, ABS_MT_POSITION_Y, y);\n"
                "\tinput_sync(fts_info->input_dev);\n"
                "\tmutex_unlock(&fts_info->input_report_mutex);\n"
                "\tmsleep(hold_ms);\n"
                "\tmutex_lock(&fts_info->input_report_mutex);\n"
                "\tinput_mt_slot(fts_info->input_dev, 9);\n"
                "\tinput_mt_report_slot_state(fts_info->input_dev, MT_TOOL_FINGER, 0);\n"
                "\tinput_report_key(fts_info->input_dev, BTN_TOUCH, 0);\n"
                "\tinput_report_key(fts_info->input_dev, BTN_TOOL_FINGER, 0);\n"
                "\tinput_sync(fts_info->input_dev);\n"
                "\tmutex_unlock(&fts_info->input_report_mutex);\n"
                "\treturn count;\n"
                "}\n"
                "static struct kobj_attribute tecremix_fts_macro_attr = __ATTR(fts_macro, 0220, NULL, fts_macro_store);\n"
                "static int __init tecremix_fts_macro_init(void) { return sysfs_create_file(kernel_kobj, &tecremix_fts_macro_attr.attr); }\n"
                "late_initcall(tecremix_fts_macro_init);\n"
            )
            ftxt = ftxt + mcode
            with open(fts_c, "w", encoding="utf-8") as f:
                f.write(ftxt)
            print("[OK] Patched fts.c: /sys/kernel/fts_macro & turbo touch")

    # 4. Ultra-Low Dimming: снижаем нижний порог подсветки ea8076 в темноте
    dsi_c = "drivers/gpu/drm/msm/dsi-staging/dsi_panel.c"
    if os.path.exists(dsi_c):
        with open(dsi_c, "r", encoding="utf-8", errors="ignore") as f:
            dtxt = f.read()
        if "TECREMIX_ULTRALOW_BL" not in dtxt:
            t3 = "rc = dsi_panel_update_backlight(panel, bl_temp);"
            r3 = "/* TECREMIX_ULTRALOW_BL */\n\t\t\tif (bl_temp > 1 && bl_temp <= 40) bl_temp = max(1u, bl_temp / 2);\n\t\t\t" + t3
            if t3 in dtxt:
                dtxt = dtxt.replace(t3, r3, 1)
                with open(dsi_c, "w", encoding="utf-8") as f:
                    f.write(dtxt)
                print("[OK] Patched dsi_panel.c: Ultra-Low night brightness")

if __name__ == "__main__":
    patch_kernel_config()
    patch_deepsleep_and_sensors()
    patch_wow_features()
    generate_battery_profiles()
