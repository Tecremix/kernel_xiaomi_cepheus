import os, re

def patch_ksu():
    for base in ["KernelSU-Next/kernel", "drivers/kernelsu"]:
        if os.path.exists(base):
            for r, _, fs in os.walk(base, followlinks=True):
                for fn in fs:
                    if fn.endswith(".c"):
                        fp = os.path.join(r, fn)
                        d = open(fp).read()
                        if ("EPOLLIN" in d or "__poll_t" in d) and "<linux/poll.h>" not in d:
                            open(fp, "w").write("#include <linux/poll.h>\n" + d)
    for fp in ["fs/read_write.c", "fs/exec.c", "fs/stat.c", "fs/devpts/inode.c", "fs/open.c", "drivers/input/input.c"]:
        if os.path.exists(fp):
            d = open(fp).read()
            d = re.sub(r"extern\s+int\s+ksu_handle_[a-zA-Z0-9_]+\s*\([^;]*\);\s*", "", d)
            d = re.sub(r"\bksu_handle_[a-zA-Z0-9_]+\s*\([^;]*\);", "(void)0;", d)
            open(fp, "w").write(d)

def patch_cfg():
    dc = "arch/arm64/configs/cepheus_defconfig"
    drop = ["CONFIG_LOCALVERSION", "CONFIG_CPU_FREQ_DEFAULT_GOV_", "CONFIG_DEFAULT_TCP_CONG", "CONFIG_DEFAULT_CUBIC", "CONFIG_DEFAULT_BBR", "CONFIG_KSU"]
    txt = "\n".join(l for l in open(dc).read().splitlines() if not any(l.startswith(p) or l.startswith("# " + p) for p in drop)) + "\n"
    cfgs = ['CONFIG_LOCALVERSION="-Tecremix"', "CONFIG_CPU_FREQ_GOV_SCHEDUTIL=y", "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y", "# CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE is not set", "CONFIG_MODULES=y", "CONFIG_KPROBES=y", "CONFIG_HAVE_KPROBES=y", "CONFIG_KPROBE_EVENTS=y", "CONFIG_KSU=y", "CONFIG_KSU_KPROBES_HOOK=y", "# CONFIG_KSU_MANUAL_HOOK is not set", "CONFIG_OVERLAY_FS=y", "CONFIG_ZRAM=y", "CONFIG_CRYPTO_ZSTD=y", "CONFIG_ZRAM_DEF_COMP_ZSTD=y", "CONFIG_TCP_CONG_ADVANCED=y", "CONFIG_TCP_CONG_BBR=y", "CONFIG_DEFAULT_BBR=y", "# CONFIG_DEFAULT_CUBIC is not set", 'CONFIG_DEFAULT_TCP_CONG="bbr"', "CONFIG_NET_SCH_FQ_CODEL=y", "CONFIG_NETFILTER_ADVANCED=y", "CONFIG_NETFILTER_XT_TARGET_HL=y", "CONFIG_IP_NF_TARGET_TTL=y", "CONFIG_IP6_NF_TARGET_HL=y", "CONFIG_TUN=y", "CONFIG_WIREGUARD=y"]
    for c in cfgs:
        k = c.replace("# ", "").split("=")[0].split(" ")[0]
        txt = re.sub(rf"^# {k} is not set$", "", txt, flags=re.MULTILINE)
        txt = re.sub(rf"^{k}=.*$", "", txt, flags=re.MULTILINE) + f"\n{c}"
    open(dc, "w").write(txt.strip() + "\n")

def patch_batt_and_fstab():
    dts, raw, out = "arch/arm64/boot/dts/qcom", "scripts/tecremix/raw_micode", "scripts/tecremix/profiles"
    os.makedirs(out, exist_ok=True)
    for fn in os.listdir(dts):
        if fn.endswith((".dts", ".dtsi")) and ("cepheus" in fn or "sm8150" in fn):
            fp = dts + "/" + fn
            d = open(fp).read()
            if "firmware" in d and "fstab" in d:
                open(fp, "w").write(re.sub(r'(mnt_flags\s*=\s*")ro,', r'\1rw,', d))
    open(out + "/3300.dtsi", "w").write(open(dts + "/batterydata-F1-atl-3300mah.dtsi").read())
    def mk(src, cap):
        r = re.sub(r"qcom,[a-zA-Z0-9_-]+\s*\{", "qcom,f1_atl {", src, count=1)
        r = re.sub(r'qcom,battery-type\s*=\s*"[^"]+";', 'qcom,battery-type = "f1_atl";', r)
        r = re.sub(r"qcom,batt-id-kohm\s*=\s*<\d+>;", "qcom,batt-id-kohm = <68>;", r) if "qcom,batt-id-kohm" in r else r.replace('qcom,battery-type = "f1_atl";', 'qcom,battery-type = "f1_atl";\n\tqcom,batt-id-kohm = <68>;')
        r = re.sub(r"qcom,nom-batt-capacity-mah\s*=\s*<\d+>;", f"qcom,nom-batt-capacity-mah = <{cap}>;", r)
        r = re.sub(r"qcom,fastchg-current-ma\s*=\s*<\d+>;", "qcom,fastchg-current-ma = <6000>;", r)
        r = re.sub(r"qcom,max-voltage-uv\s*=\s*<\d+>;", "qcom,max-voltage-uv = <4400000>;", r)
        r = re.sub(r"qcom,fg-cc-cv-threshold-mv\s*=\s*<\d+>;", "qcom,fg-cc-cv-threshold-mv = <4390>;", r)
        r = re.sub(r"qcom,fg-ffc-cc-cv-threshold-mv\s*=\s*<\d+>;", "qcom,fg-ffc-cc-cv-threshold-mv = <4390>;", r)
        r = re.sub(r"44[58]0000", "4400000", r)
        j = "qcom,jeita-fcc-ranges = <0 50 390000\n\t\t\t\t 51 100 1200000\n\t\t\t\t 101 150 3000000\n\t\t\t\t 151 420 6000000\n\t\t\t\t 421 450 4500000\n\t\t\t\t 451 580 1900000>;"
        r = re.sub(r"qcom,jeita-fcc-ranges\s*=\s*<[^>]+>;", j, r)
        return re.sub(r"(3301000\s+4200000\s+)\d+", r"\g<1>6000000", r)
    open(out + "/3900.dtsi", "w").write(mk(open(raw + "/E5G-3700.dtsi").read(), 3900))
    open(out + "/4000.dtsi", "w").write(mk(open(dts + "/batterydata-F11-gyu-4000mah.dtsi").read(), 4000))
    open(out + "/4030.dtsi", "w").write(mk(open(dts + "/batterydata-F11-sun-4000mah.dtsi").read(), 4030))
    open(out + "/5000.dtsi", "w").write(mk(open(raw + "/apollo-5000.dtsi").read(), 5000))

def patch_alarmtimer_miui14():
    print("[*] Applying MIUI 14 Deep Sleep fix to kernel/time/alarmtimer.c...")
    p = "kernel/time/alarmtimer.c"
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            code = f.read()
        old_3s = """	if (ktime_to_ns(min) < 3 * NSEC_PER_SEC) {
		__pm_wakeup_event(ws, 3 * MSEC_PER_SEC);
		return -EBUSY;
	}"""
        old_2s = """	if (ktime_to_ns(min) < 2 * NSEC_PER_SEC) {
		__pm_wakeup_event(ws, 2 * MSEC_PER_SEC);
		return -EBUSY;
	}"""
        new_blk = """	/* Tecremix MIUI 14 (A13): prevent short background alarm spam from blocking Deep Sleep */
	if (ktime_to_ns(min) > 0 && ktime_to_ns(min) < 10 * NSEC_PER_SEC)
		return 0;"""
        if old_3s in code:
            code = code.replace(old_3s, new_blk, 1)
        elif old_2s in code:
            code = code.replace(old_2s, new_blk, 1)
        with open(p, "w", encoding="utf-8") as f:
            f.write(code)
        print("[+] alarmtimer.c patched successfully!")

    print("[*] Tuning DSI panel timings (72Hz -> 66Hz green-free, 90Hz clockrate -> 1.65GHz)...")
    dts_dir = "arch/arm64/boot/dts/qcom"
    if os.path.isdir(dts_dir):
        for fn in os.listdir(dts_dir):
            if "ea8076" in fn and fn.endswith(".dtsi"):
                fp = os.path.join(dts_dir, fn)
                with open(fp, "r", encoding="utf-8") as f:
                    dts = f.read()
                orig = dts
                dts = dts.replace("qcom,mdss-dsi-panel-framerate = <72>;", "qcom,mdss-dsi-panel-framerate = <66>;")
                dts = dts.replace("qcom,mdss-dsi-panel-clockrate = <1320000000>;", "qcom,mdss-dsi-panel-clockrate = <1210000000>;")
                dts = dts.replace("qcom,mdss-dsi-panel-clockrate = <1540000000>;", "qcom,mdss-dsi-panel-clockrate = <1650000000>;")
                if dts != orig:
                    with open(fp, "w", encoding="utf-8") as f:
                        f.write(dts)
                    print(f"[+] Updated timings in {fn}")

def patch_wireguard():
    print("[*] Integrating native WireGuard into kernel tree...")
    import subprocess, shutil
    if not os.path.exists("net/wireguard"):
        subprocess.run(["git", "clone", "--depth=1", "https://github.com", "/tmp/wg_compat"], check=True)
        subprocess.run(["bash", "/tmp/wg_compat/kernel-tree-scripts/jury-rig.sh", "."], check=True)
        shutil.rmtree("/tmp/wg_compat", ignore_errors=True)
        print("[+] WireGuard sources linked via jury-rig.sh!")
    defcfg = "arch/arm64/configs/cepheus_defconfig"
    if os.path.exists(defcfg):
        with open(defcfg, "r", encoding="utf-8") as f:
            cfg = f.read()
        if "CONFIG_WIREGUARD=y" not in cfg:
            cfg = cfg.replace("# CONFIG_WIREGUARD is not set", "CONFIG_WIREGUARD=y")
            if "CONFIG_WIREGUARD=y" not in cfg:
                cfg += "\nCONFIG_WIREGUARD=y\n"
            with open(defcfg, "w", encoding="utf-8") as f:
                f.write(cfg)
            print("[+] Enabled CONFIG_WIREGUARD=y in cepheus_defconfig")

if __name__ == "__main__":
    patch_ksu(); patch_cfg(); patch_batt_and_fstab(); patch_alarmtimer_miui14(); patch_wireguard(); print("[OK] ALL DONE")
