<p align="center"><img src="assets/logo.svg" width="72" height="72" alt=""></p>
<h1 align="center">ImmichGuard</h1>

<p align="center">
  <a href="README.md">English</a> · <a href="https://github.com/jimmyhuang22/ImmichGuard/releases/tag/v1.3.0-rc.4">下载</a> · <a href="INSTALL.md">安装</a> · <a href="OPERATIONS.md">恢复</a>
</p>

**ImmichGuard 用于只读挂载的 Immich 外部图库，防止合并时删掉的重复照片在重新扫描后又回到图库。**

只读挂载时，Immich 没有权限删除硬盘上的文件。即使清空回收站，副本仍在原来的文件夹里，下次扫描时就可能再次入库。

ImmichGuard 让你继续用 Immich 自带的「重复项」功能。你选好要保留的照片，Guard 确认合并成功后，就把另一张移到扫描范围之外。**无需修改 Immich 源码，也不用给 Immich 写权限。**

![Immich 重复项页面，左边保留日落原图，右边舍弃 Trips 里的副本。](assets/duplicates.png)

## 点了「Trash 1」，另一张去哪了？

Guard 先把两张照片和对应的 XMP 备份到独立救援盘，再向 Immich 提交你的选择。确认成功后，左边的原图留在原处，右边的副本和它的 XMP 移到图库外的 `hold/`。

**这不会腾出磁盘空间。** 两张照片都还在，救援盘上也各有一份。选错了先别清空回收站，趁照片还没过期[恢复这一组](OPERATIONS.md)。

## 占多少内存和 CPU？

平时浏览照片，网关会把请求直接转给 Immich。Guard 无需自己扫描整个图库。

- **空闲实测**　v1.2.0 的两次采样中，Guard 容器内存都在 **28 MiB** 左右，CPU 均为 **0.01%**。不含网关和 Immich。
- **当前预览版**　[Compose 配置](deploy/standalone.yaml) 给 Guard 设的上限是 1 核 CPU、256 MiB 内存。rc.4 合并时的峰值尚未测量。

## 安装前先看这三点

- Immich 只读挂载 `Photos/`。Guard 需要写权限，才能把文件移到同一个挂载点下的 `hold/`。
- 所有客户端都要经过随附的网关。部分写入会受限。普通删除不会触发隔离。
- 请另外备份图库和数据库。Guard 无法暂停回收站自动清理，也管不到其他程序重新下载的文件。

当前预览版适合单人管理一个本地图库。独立安装验证环境为 Ubuntu 24.04、AMD64、Docker Compose 和 Immich 4.0.0。

<details>
<summary>支持哪些照片、视频和 XMP？</summary>

支持 JPEG、PNG、WebP、AVIF、HEIC 和 GIF。XMP 文件名要保留照片扩展名，例如 `photo.jpg.xmp`。单独的静态照片不需要数据库凭据。视频支持 MOV、MP4 和 M4V。实况照片的图片和视频要在同一目录，去掉扩展名后同名。舍弃视频组件需要[额外的数据库只读检查](INSTALL.md)。

暂不支持网络文件系统、多个存储根目录、多人托管、Immich 内部上传、隐藏路径、编辑过或已堆叠的照片，以及其他程序同时修改文件的情况。原生手机 App 尚未验证。

</details>

<details>
<summary>查看网关和存储架构图</summary>

![浏览请求交给 Immich，Guard 负责合并请求、保存救援副本和隔离文件。](assets/architecture.zh-CN.svg)

[查看高清原图（SVG）](https://raw.githubusercontent.com/jimmyhuang22/ImmichGuard/main/assets/architecture.zh-CN.svg)

</details>

## 不用自己的照片，先试一遍

[下载预览版源码 ZIP](https://github.com/jimmyhuang22/ImmichGuard/releases/tag/v1.3.0-rc.4) 并解压。准备一台独立的 Linux AMD64 测试机，安装 Python 3.11 或更高版本、Docker Buildx 和支持 `!override` 的 Compose。在解压后的目录里运行以下命令。

```sh
python3 -IB tests/layout.py
python3 -IB tests/config.py
python3 -IB tools/build.py
docker pull caddy:2.11.7-alpine
python3 -IB tests/direct.py "local/immich-guard:$(cat VERSION)"
```

这次自测用合成文件和模拟的 Immich 接口，无需账号，也不用挂载图库。最后看到 `Standalone Caddy round trip and ledger checks passed` 就表示通过了。

然后按[安装指南](INSTALL.md)接入测试副本，合并一组再重扫。保留的照片应该能打开，舍弃的那张不再出现。如果 `ig jobs` 显示 `review`，先[检查作业](OPERATIONS.md)，别重复提交。

ImmichGuard 由社区独立维护，与 Immich 官方团队无隶属关系。[MIT 许可证](LICENSE) · [参与开发](CONTRIBUTING.md) · [安全与隐私](SECURITY.md) · [版本记录](CHANGELOG.md)
