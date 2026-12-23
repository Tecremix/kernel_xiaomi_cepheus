import os, re, shutil

def patch_ksu_kconfig():
    kc = "drivers/kernelsu/Kconfig"
    if os.path.exists(kc):
        k = open(kc).read()
        if "config KSU_SUSFS" not in k:
            add = """
config KSU_SUSFS
    bool "SUSFS"
    default y
config KSU_SUSFS_SUS_PATH
    bool "SUS_PATH"
    default y
config KSU_SUSFS_SUS_MOUNT
    bool "SUS_MOUNT"
    default y
config KSU_SUSFS_AUTO_ADD_SUS_KSU_DEFAULT_MOUNT
    bool "AUTO_ADD_SUS_KSU_DEFAULT_MOUNT"
    default y
config KSU_SUSFS_AUTO_ADD_SUS_BIND_MOUNT
    bool "AUTO_ADD_SUS_BIND_MOUNT"
    default y
config KSU_SUSFS_SUS_KSTAT
    bool "SUS_KSTAT"
    default y
config KSU_SUSFS_TRY_UMOUNT
    bool "TRY_UMOUNT"
    default y
config KSU_SUSFS_AUTO_ADD_TRY_UMOUNT_FOR_BIND_MOUNT
    bool "AUTO_ADD_TRY_UMOUNT_FOR_BIND_MOUNT"
    default y
config KSU_SUSFS_SPOOF_UNAME
    bool "SPOOF_UNAME"
    default y
config KSU_SUSFS_ENABLE_LOG
    bool "ENABLE_LOG"
    default y
config KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS
    bool "HIDE_KSU_SUSFS_SYMBOLS"
    default y
config KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG
    bool "SPOOF_CMDLINE_OR_BOOTCONFIG"
    default y
config KSU_SUSFS_OPEN_REDIRECT
    bool "OPEN_REDIRECT"
    default y
config KSU_SUSFS_SUS_SU
    bool "SUS_SU"
    default n
"""
            open(kc, "w").write(k.replace("endmenu", add + "\nendmenu", 1))

def patch_kernel_config():
    defconfig = "arch/arm64/configs/cepheus_defconfig"
    txt = open(defconfig).read()
    drop = ["CONFIG_LOCALVERSION", "CONFIG_CPU_FREQ_DEFAULT_GOV_", "CONFIG_DEFAULT_TCP_CONG", "CONFIG_DEFAULT_CUBIC", "CONFIG_DEFAULT_BBR", "CONFIG_KSU"]
    lines = [l for l in txt.splitlines() if not any(l.startswith(p) or l.startswith("# " + p) for p in drop)]
    txt = "\n".join(lines) + "\n"
    cfgs = [
        'CONFIG_LOCALVERSION="-Tecremix"',
        "CONFIG_CPU_FREQ_GOV_SCHEDUTIL=y",
        "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y",
        "# CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE is not set",
        "CONFIG_KSU=y",
        "CONFIG_KSU_KPROBES_HOOK=y",
        "# CONFIG_KSU_MANUAL_HOOK is not set",
        "CONFIG_KSU_SUSFS=y",
        "CONFIG_KSU_SUSFS_SUS_PATH=y",
        "CONFIG_KSU_SUSFS_SUS_MOUNT=y",
        "CONFIG_KSU_SUSFS_AUTO_ADD_SUS_KSU_DEFAULT_MOUNT=y",
        "CONFIG_KSU_SUSFS_AUTO_ADD_SUS_BIND_MOUNT=y",
        "CONFIG_KSU_SUSFS_SUS_KSTAT=y",
        "CONFIG_KSU_SUSFS_TRY_UMOUNT=y",
        "CONFIG_KSU_SUSFS_AUTO_ADD_TRY_UMOUNT_FOR_BIND_MOUNT=y",
        "CONFIG_KSU_SUSFS_SPOOF_UNAME=y",
        "CONFIG_KSU_SUSFS_ENABLE_LOG=y",
        "CONFIG_KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS=y",
        "CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG=y",
        "CONFIG_KSU_SUSFS_OPEN_REDIRECT=y",
        "# CONFIG_KSU_SUSFS_SUS_SU is not set",
        "CONFIG_OVERLAY_FS=y",
        "CONFIG_ZRAM=y",
        "CONFIG_CRYPTO_ZSTD=y",
        "CONFIG_ZRAM_DEF_COMP_ZSTD=y",
        "CONFIG_TCP_CONG_ADVANCED=y",
        "CONFIG_TCP_CONG_BBR=y",
        "CONFIG_DEFAULT_BBR=y",
        "# CONFIG_DEFAULT_CUBIC is not set",
        'CONFIG_DEFAULT_TCP_CONG="bbr"',
        "CONFIG_NET_SCH_FQ_CODEL=y",
        "CONFIG_NETFILTER_ADVANCED=y",
        "CONFIG_NETFILTER_XT_TARGET_HL=y",
        "CONFIG_IP_NF_TARGET_TTL=y",
        "CONFIG_IP6_NF_TARGET_HL=y",
        "CONFIG_TUN=y",
        "CONFIG_WIREGUARD=y",
    ]
    for c in cfgs:
        k = c.replace("# ", "").split("=")[0].split(" ")[0]
        txt = re.sub(rf"^# {k} is not set$", "", txt, flags=re.MULTILINE)
        txt = re.sub(rf"^{k}=.*$", "", txt, flags=re.MULTILINE)
        txt += f"\n{c}"
    open(defconfig, "w").write(txt.strip() + "\n")

def patch_fstab_rw():
    for fn in os.listdir("arch/arm64/boot/dts/qcom"):
        if fn.endswith((".dts", ".dtsi")) and ("cepheus" in fn or "sm8150" in fn):
            fp = "arch/arm64/boot/dts/qcom/" + fn
            d = open(fp).read()
            if "firmware" in d and "fstab" in d:
                open(fp, "w").write(re.sub(r'(mnt_flags\s*=\s*")ro,', r'\1rw,', d))

def gen_batt():
    dts = "arch/arm64/boot/dts/qcom"
    f1 = open(dts + "/batterydata-F1-atl-3300mah.dtsi").read()
    f11 = open(dts + "/batterydata-F11-gyu-4000mah.dtsi").read()
    os.makedirs("scripts/tecremix/profiles", exist_ok=True)
    open("scripts/tecremix/profiles/3300.dtsi", "w").write(f1)
    def mk(src, cap, cut=3400000):
        r = re.sub(r"qcom,[a-zA-Z0-9_-]+\s*\{", "qcom,f1_atl {", src, count=1)
        r = re.sub(r'qcom,battery-type\s*=\s*"[^"]+";', 'qcom,battery-type = "f1_atl";', r)
        r = re.sub(r"qcom,batt-id-kohm\s*=\s*<\d+>;", "qcom,batt-id-kohm = <68>;", r) if "qcom,batt-id-kohm" in r else r.replace('qcom,battery-type = "f1_atl";', 'qcom,battery-type = "f1_atl";\n\tqcom,batt-id-kohm = <68>;')
        r = re.sub(r"qcom,nom-batt-capacity-mah\s*=\s*<\d+>;", f"qcom,nom-batt-capacity-mah = <{cap}>;", r)
        r = re.sub(r"qcom,fastchg-current-ma\s*=\s*<\d+>;", "qcom,fastchg-current-ma = <6000>;", r)
        r = re.sub(r"qcom,v-cutoff-uv\s*=\s*<\d+>;", f"qcom,v-cutoff-uv = <{cut}>;", r)
        j = "qcom,jeita-fcc-ranges = <0 50 390000\n\t\t\t\t 51 100 1200000\n\t\t\t\t 101 150 3000000\n\t\t\t\t 151 420 6000000\n\t\t\t\t 421 450 4500000\n\t\t\t\t 451 580 1900000>;"
        r = re.sub(r"qcom,jeita-fcc-ranges\s*=\s*<[^>]+>;", j, r)
        return re.sub(r"(3301000\s+4200000\s+)\d+", r"\g<1>6000000", r)
    open("scripts/tecremix/profiles/4000.dtsi", "w").write(mk(f11, 4000))
    open("scripts/tecremix/profiles/4030.dtsi", "w").write(mk(f11, 4030))
    open("scripts/tecremix/profiles/5000.dtsi", "w").write(mk(f11, 5000, 3350000))
    f39 = re.sub(r"qcom,nom-batt-capacity-mah\s*=\s*<\d+>;", "qcom,nom-batt-capacity-mah = <3900>;", f1)
    f39 = re.sub(r"qcom,fastchg-current-ma\s*=\s*<\d+>;", "qcom,fastchg-current-ma = <6000>;", f39)
    open("scripts/tecremix/profiles/3900.dtsi", "w").write(re.sub(r"(3301000\s+4200000\s+)\d+", r"\g<1>6000000", f39))

patch_ksu_kconfig()
patch_kernel_config()
patch_fstab_rw()
gen_batt()
print("[OK] Clean A13 + KSUN + SUSFS ready")

def strip_old_ksu_hooks():
    targets = [
        "fs/read_write.c",
        "fs/exec.c",
        "fs/stat.c",
        "fs/devpts/inode.c",
        "fs/open.c",
        "drivers/input/input.c",
    ]
    for fp in targets:
        if not os.path.exists(fp):
            continue
        d = open(fp).read()
        d = re.sub(r"extern\s+int\s+ksu_handle_[a-zA-Z0-9_]+\s*\([^;]*\);\s*", "", d)
        d = re.sub(r"\bksu_handle_[a-zA-Z0-9_]+\s*\([^;]*\);", "(void)0;", d)
        open(fp, "w").write(d)
        print(f"[OK] Neutralized legacy ksu_handle in {fp}")

strip_old_ksu_hooks()

def fix_ksun_414_poll():
    fp = "drivers/kernelsu/policy/uid_policy.c"
    if os.path.exists(fp):
        d = open(fp).read()
        if "<linux/poll.h>" not in d:
            open(fp, "w").write("#include <linux/poll.h>\n" + d)
            print("[OK] Added <linux/poll.h> to uid_policy.c")

fix_ksun_414_poll()

def fix_ksun_414_headers():
    import glob
    for fp in glob.glob("drivers/kernelsu/**/*.c", recursive=True):
        d = open(fp).read()
        if ("EPOLLIN" in d or "__poll_t" in d) and "<linux/poll.h>" not in d:
            open(fp, "w").write("#include <linux/poll.h>\n" + d)
            print(f"[OK] Added <linux/poll.h> to {fp}")

fix_ksun_414_headers()
