// electron-builder afterPack 钩子：对打好的 .app 做 ad-hoc 代码签名。
//
// 为什么需要：在 Apple Silicon 上，所有可执行文件都必须带签名才能运行。我们
// 往 .app 里塞了 python-build-standalone 及第三方原生扩展（.so/.dylib），未签名
// 会被 Gatekeeper 拦截、甚至报“已损坏”。ad-hoc 签名（codesign -s -）免证书、
// 免费，能让本机自洽，并让用户通过“系统设置 → 隐私与安全性 → 仍要打开”手动放行。
//
// 注意：ad-hoc 签名不等于 Apple 公证。对外正式分发仍需 Developer ID + notarize。

const { execFileSync } = require("child_process");
const path = require("path");

exports.default = async function afterPack(context) {
  if (context.electronPlatformName !== "darwin") return;

  const appName = `${context.packager.appInfo.productFilename}.app`;
  const appPath = path.join(context.appOutDir, appName);

  try {
    // 先清除扩展属性（resource fork / Finder info / com.apple.* 等），否则 codesign
    // 会报 “resource fork, Finder information, or similar detritus not allowed”。
    // 这些 xattr 来自 tar 解压的 python-standalone 与拷贝过程。
    console.log(`[afterPack] clearing extended attributes ...`);
    execFileSync("xattr", ["-cr", appPath], { stdio: "inherit" });

    console.log(`[afterPack] ad-hoc signing ${appPath} ...`);
    // --deep: 递归签名内部所有可执行/动态库；--force: 覆盖已有签名；-s -: ad-hoc
    execFileSync(
      "codesign",
      ["--force", "--deep", "--sign", "-", "--timestamp=none", appPath],
      { stdio: "inherit" },
    );
    console.log("[afterPack] ad-hoc signing done.");
  } catch (err) {
    console.error("[afterPack] sign step failed:", err.message);
    throw err;
  }
};
