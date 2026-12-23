import os, re

def patch_ksu():
    for kc in ["drivers/kernelsu/Kconfig", "KernelSU-Next/kernel/Kconfig"]:
        if os.path.exists(kc) and "config KSU_SUSFS" not in open(kc).read():
            add = '\nconfig KSU_SUSFS\n\tbool "SUSFS"\n\tdefault y\nconfig KSU_SUSFS_SUS_PATH\n\tbool "SUS_PATH"\n\tdefault y\nconfig KSU_SUSFS_SUS_MOUNT\n\tbool "SUS_MOUNT"\n\tdefault y\nconfig KSU_SUSFS_AUTO_ADD_SUS_KSU_DEFAULT_MOUNT\n\tbool "AUTO_KSU_MNT"\n\tdefault y\nconfig KSU_SUSFS_AUTO_ADD_SUS_BIND_MOUNT\n\tbool "AUTO_BIND_MNT"\n\tdefault y\nconfig KSU_SUSFS_SUS_KSTAT\n\tbool "SUS_KSTAT"\n\tdefault y\nconfig KSU_SUSFS_TRY_UMOUNT\n\tbool "TRY_UMOUNT"\n\tdefault y\nconfig KSU_SUSFS_AUTO_ADD_TRY_UMOUNT_FOR_BIND_MOUNT\n\tbool "AUTO_TRY_UMNT"\n\tdefault y\nconfig KSU_SUSFS_SPOOF_UNAME\n\tbool "SPOOF_UNAME"\n\tdefault y\nconfig KSU_SUSFS_ENABLE_LOG\n\tbool "ENABLE_LOG"\n\tdefault y\nconfig KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS\n\tbool "HIDE_SYM"\n\tdefault y\nconfig KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG\n\tbool "SPOOF_CMD"\n\tdefault y\nconfig KSU_SUSFS_OPEN_REDIRECT\n\tbool "OPEN_REDIR"\n\tdefault y\nconfig KSU_SUSFS_SUS_SU\n\tbool "SUS_SU"\n\tdefault n\n'
            open(kc, "w").write(open(kc).read().replace("endmenu", add + "\nendmenu", 1))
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
    cfgs = ['CONFIG_LOCALVERSION="-Tecremix"', "CONFIG_CPU_FREQ_GOV_SCHEDUTIL=y", "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y", "# CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE is not set", "CONFIG_KSU=y", "CONFIG_KSU_KPROBES_HOOK=y", "# CONFIG_KSU_MANUAL_HOOK is not set", "CONFIG_KSU_SUSFS=y", "CONFIG_KSU_SUSFS_SUS_PATH=y", "CONFIG_KSU_SUSFS_SUS_MOUNT=y", "CONFIG_KSU_SUSFS_AUTO_ADD_SUS_KSU_DEFAULT_MOUNT=y", "CONFIG_KSU_SUSFS_AUTO_ADD_SUS_BIND_MOUNT=y", "CONFIG_KSU_SUSFS_SUS_KSTAT=y", "CONFIG_KSU_SUSFS_TRY_UMOUNT=y", "CONFIG_KSU_SUSFS_AUTO_ADD_TRY_UMOUNT_FOR_BIND_MOUNT=y", "CONFIG_KSU_SUSFS_SPOOF_UNAME=y", "CONFIG_KSU_SUSFS_ENABLE_LOG=y", "CONFIG_KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS=y", "CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG=y", "CONFIG_KSU_SUSFS_OPEN_REDIRECT=y", "# CONFIG_KSU_SUSFS_SUS_SU is not set", "CONFIG_OVERLAY_FS=y", "CONFIG_ZRAM=y", "CONFIG_CRYPTO_ZSTD=y", "CONFIG_ZRAM_DEF_COMP_ZSTD=y", "CONFIG_TCP_CONG_ADVANCED=y", "CONFIG_TCP_CONG_BBR=y", "CONFIG_DEFAULT_BBR=y", "# CONFIG_DEFAULT_CUBIC is not set", 'CONFIG_DEFAULT_TCP_CONG="bbr"', "CONFIG_NET_SCH_FQ_CODEL=y", "CONFIG_NETFILTER_ADVANCED=y", "CONFIG_NETFILTER_XT_TARGET_HL=y", "CONFIG_IP_NF_TARGET_TTL=y", "CONFIG_IP6_NF_TARGET_HL=y", "CONFIG_TUN=y", "CONFIG_WIREGUARD=y"]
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

if __name__ == "__main__":
    patch_ksu(); patch_cfg(); patch_batt_and_fstab(); print("[OK] ALL DONE")
