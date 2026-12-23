"""WebGL in the workers (#52): the flags `worker/gl-flags` picks, and the image that makes them work."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GL = ROOT / "worker" / "gl-flags"
VULKAN = "--use-angle=vulkan --ignore-gpu-blocklist --enable-gpu-rasterization"
SOFTWARE = "--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist"


def flags(tmp_path, *, node=True, driver="amdgpu", icd=True, icd_name="radeon_icd.json") -> str:
    """What gl-flags prints on a fake host: a render node (or none), the kernel driver behind it, Mesa's ICD file."""
    (tmp_path / "dev").mkdir(parents=True, exist_ok=True)
    if node:
        (tmp_path / "dev" / "renderD128").touch()
    if driver:
        (tmp_path / "drivers" / driver).mkdir(parents=True, exist_ok=True)
        dev = tmp_path / "sys" / "renderD128" / "device"
        dev.mkdir(parents=True, exist_ok=True)
        (dev / "driver").symlink_to(tmp_path / "drivers" / driver)
    (tmp_path / "icd").mkdir(parents=True, exist_ok=True)
    if icd:
        (tmp_path / "icd" / icd_name).touch()
    out = subprocess.run(["sh", str(GL)], capture_output=True, text=True, check=True, env={
        "PATH": os.environ["PATH"], "DRI_NODE": str(tmp_path / "dev" / "renderD128"),
        "DRM_SYSFS": str(tmp_path / "sys"), "VK_ICD_DIR": str(tmp_path / "icd")})
    return out.stdout.strip()


def test_an_amd_gpu_with_its_driver_renders_webgl_through_vulkan(tmp_path):
    assert flags(tmp_path) == VULKAN


def test_the_icd_file_is_found_under_the_names_of_debian_ubuntu_and_fedora(tmp_path):
    assert flags(tmp_path / "ubuntu", icd_name="radeon_icd.x86_64.json") == VULKAN


def test_no_render_node_stays_on_swiftshader(tmp_path):
    assert flags(tmp_path, node=False, driver="") == SOFTWARE


def test_another_gpu_or_a_missing_driver_file_stays_on_swiftshader(tmp_path):
    """Vulkan without a working device leaves Chrome with no WebGL at all (measured 2026-11-20): never risked."""
    assert flags(tmp_path / "nvidia", driver="nvidia") == SOFTWARE
    assert flags(tmp_path / "noicd", icd=False) == SOFTWARE


def test_no_mode_goes_back_to_mesa_egl_which_was_llvmpipe(tmp_path):
    for case in (flags(tmp_path / "a"), flags(tmp_path / "b", node=False, driver="")):
        assert "gl-egl" not in case and "--ignore-gpu-blocklist" in case


def test_the_image_has_the_driver_and_the_entrypoint_asks_gl_flags():
    container = (ROOT / "worker" / "Containerfile").read_text()
    entry = (ROOT / "worker" / "entrypoint.sh").read_text()
    assert "mesa-vulkan-drivers" in container and "COPY gl-flags /usr/local/bin/gl-flags" in container
    assert "/usr/local/bin/gl-flags" in entry and "gl-egl" not in entry   # the old EGL branch is gone
    assert 'echo "WebGL flags: $GL_FLAGS" >&2' in entry   # the mode picked is in `podman logs`
    assert os.access(GL, os.X_OK)
