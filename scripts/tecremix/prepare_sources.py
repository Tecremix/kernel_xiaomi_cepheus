import os, re, shutil

def patch_kernel_config():
    defconfig = "arch/arm64/configs/cepheus_defconfig"
    with open(defconfig, "r") as f:
        txt = f.read()

    if "CONFIG_LOCALVERSION=" in txt:
        txt = re.sub(r'CONFIG_LOCALVERSION=".*"', 'CONFIG_LOCALVERSION="-Tecremix"', txt)
    else:
        txt += '\nCONFIG_LOCALVERSION="-Tecremix"\n'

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
        "CONFIG_KSU_MANUAL_HOOK=y",
        "CONFIG_KSU_WITH_KPROBES=n",
        "CONFIG_KSU_SUSFS=y",
        "CONFIG_KSU_SUSFS_SUS_PATH=y",
        "CONFIG_KSU_SUSFS_SUS_MOUNT=y",
        "CONFIG_KSU_SUSFS_SUS_KSTAT=y",
        "CONFIG_KSU_SUSFS_TRY_UMOUNT=y",
        "CONFIG_KSU_SUSFS_SPOOF_UNAME=y",
        "CONFIG_KSU_SUSFS_ENABLE_LOG=y",
        "# CONFIG_KSU_SUSFS_SUS_SU is not set",
        "CONFIG_CPU_FREQ_GOV_SCHEDUTIL=y",
        "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y",
        "# CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE is not set",
        "CONFIG_ZRAM=y",
        "CONFIG_CRYPTO_ZSTD=y",
        "CONFIG_ZRAM_DEF_COMP_ZSTD=y",
        "CONFIG_NETFILTER_XT_TARGET_HL=y",
        "CONFIG_TUN=y",
        "CONFIG_WIREGUARD=y",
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
    return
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

def generate_battery_profiles():
    dts_dir = "arch/arm64/boot/dts/qcom"
    f1_orig = os.path.join(dts_dir, "batterydata-F1-atl-3300mah.dtsi")
    f11_orig = os.path.join(dts_dir, "batterydata-F11-gyu-4000mah.dtsi")
    out_dir = "scripts/tecremix/profiles"
    os.makedirs(out_dir, exist_ok=True)

    shutil.copyfile(f1_orig, os.path.join(out_dir, "3300.dtsi"))

    with open(f1_orig, "r") as f:
        f1_txt = f.read()
    with open(f11_orig, "r") as f:
        f11_txt = f.read()

    def adapt_f11_to_f1_bms(src_txt, capacity_mah, fastchg_ma=6000, cutoff_uv=3400000):
        res = re.sub(r'qcom,[a-zA-Z0-9_-]+\s*\{', 'qcom,f1_atl {', src_txt, count=1)
        res = re.sub(r'qcom,battery-type\s*=\s*"[^"]+";', 'qcom,battery-type = "f1_atl";', res)
        if "qcom,batt-id-kohm" in res:
            res = re.sub(r'qcom,batt-id-kohm\s*=\s*<\d+>;', 'qcom,batt-id-kohm = <68>;', res)
        else:
            res = res.replace('qcom,battery-type = "f1_atl";', 'qcom,battery-type = "f1_atl";\n\tqcom,batt-id-kohm = <68>;')

        res = re.sub(r'qcom,nom-batt-capacity-mah\s*=\s*<\d+>;', f'qcom,nom-batt-capacity-mah = <{capacity_mah}>;', res)
        res = re.sub(r'qcom,fastchg-current-ma\s*=\s*<\d+>;', f'qcom,fastchg-current-ma = <{fastchg_ma}>;', res)
        res = re.sub(r'qcom,v-cutoff-uv\s*=\s*<\d+>;', f'qcom,v-cutoff-uv = <{cutoff_uv}>;', res)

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

    with open(os.path.join(out_dir, "4000.dtsi"), "w") as f:
        f.write(adapt_f11_to_f1_bms(f11_txt, 4000, 6000, 3400000))
    with open(os.path.join(out_dir, "4030.dtsi"), "w") as f:
        f.write(adapt_f11_to_f1_bms(f11_txt, 4030, 6000, 3400000))
    with open(os.path.join(out_dir, "5000.dtsi"), "w") as f:
        f.write(adapt_f11_to_f1_bms(f11_txt, 5000, 6000, 3350000))

    f1_3900 = re.sub(r'qcom,nom-batt-capacity-mah\s*=\s*<\d+>;', 'qcom,nom-batt-capacity-mah = <3900>;', f1_txt)
    f1_3900 = re.sub(r'qcom,fastchg-current-ma\s*=\s*<\d+>;', 'qcom,fastchg-current-ma = <6000>;', f1_3900)
    f1_3900 = re.sub(r'(3301000\s+4200000\s+)\d+', r'\g<1>6000000', f1_3900)
    with open(os.path.join(out_dir, "3900.dtsi"), "w") as f:
        f.write(f1_3900)

    print("[OK] Generated 5 battery DTSI profiles")

if __name__ == "__main__":
    patch_kernel_config()
    # skip A16 sleep patches
    generate_battery_profiles()

def patch_extra():
    kc = "drivers/kernelsu/Kconfig"
    if os.path.exists(kc):
        k = open(kc).read()
        if "config KSU_SUSFS" not in k:
            add = '\nconfig KSU_SUSFS\n\tbool "SUSFS"\n\tdefault y\nconfig KSU_SUSFS_SUS_PATH\n\tbool "SUS_PATH"\n\tdefault y\nconfig KSU_SUSFS_SUS_MOUNT\n\tbool "SUS_MOUNT"\n\tdefault y\nconfig KSU_SUSFS_SUS_KSTAT\n\tbool "SUS_KSTAT"\n\tdefault y\nconfig KSU_SUSFS_TRY_UMOUNT\n\tbool "TRY_UMOUNT"\n\tdefault y\nconfig KSU_SUSFS_SPOOF_UNAME\n\tbool "SPOOF_UNAME"\n\tdefault y\nconfig KSU_SUSFS_ENABLE_LOG\n\tbool "ENABLE_LOG"\n\tdefault y\nconfig KSU_SUSFS_SUS_SU\n\tbool "SUS_SU"\n\tdefault n\n'
            open(kc, "w").write(k.replace("endmenu", add + "endmenu", 1))
    for fn in os.listdir("arch/arm64/boot/dts/qcom"):
        if fn.endswith((".dts", ".dtsi")) and ("cepheus" in fn or "sm8150" in fn):
            fp = "arch/arm64/boot/dts/qcom/" + fn
            d = open(fp).read()
            if "firmware" in d and "fstab" in d:
                open(fp, "w").write(re.sub(r'(mnt_flags\s*=\s*")ro,', r'\1rw,', d))
patch_extra()
