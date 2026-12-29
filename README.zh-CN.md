<p align="center"><img src="assets/logo.svg" width="88" height="88" alt=""></p>
<h1 align="center">ImmichGuard</h1>

**让 Immich 重新扫描只读外部图库时，跳过你已经清理的重复照片。**

[English](README.md) · [安装指南](INSTALL.md) · [恢复照片](OPERATIONS.md) · [首次发布说明](RELEASE.zh-CN.md) · [版本记录](CHANGELOG.md)

你在 Immich 里挑好了一张照片，把另一张扔进回收站。过了几天，同一对照片又出现在重复项里。如果 Immich 只有读取权限，被丢弃的文件可能还在原来的目录里。

装好 ImmichGuard 后，你照常在 Immich 的**实用工具 → 重复项**里挑选照片。Guard 确认合并成功后，会把你舍弃的文件移出扫描目录。Immich 仍然只读挂载图库。

![Immich 重复项页面，左边保留 Sunset-original.png，右边将 Sunset-copy.png 移入回收站](assets/duplicates.png)

*截图来自 Immich 4.0.0 的测试图库，两张日落图都是合成样图。你操作的仍是 Immich 自带的页面，Guard 在后台运行。*

## 另一张照片去哪了？

图里的 `/external` 对应磁盘上的 `Photos/`。假设你想保留左边的原图，点击右上角的 **Trash 1**。

| 文件 | 处理结果 |
| --- | --- |
| `Photos/Sunset-original.png` | 留在原处。 |
| `Photos/Trips/Sunset-copy.png` | 合并成功后移到与 `Photos/` 同级的 `hold/`，Immich 扫不到这里。 |
| 两张照片及支持的 XMP 附属文件 | 提交合并前，Guard 先在另一套文件系统上保存副本和清单。 |

Guard 会核对 Immich 的响应和处理后的照片记录，再移动文件。每组操作都有一条记录。隔离文件和救援副本会占用空间，清理重复项后磁盘可用空间可能反而变少。

> **选错了怎么办？** 先别清空回收站。暂停其他写入，在照片到期前按[恢复指南](OPERATIONS.md)操作。只在 Immich 里恢复记录，移走的文件不会自动回到原位。

## 合并请求和文件分别怎么走？

![Caddy 把合并交给 Guard。Guard 保存救援副本，核实 Immich 的结果后隔离文件。Immich 只读访问 Photos 目录。](assets/architecture.zh-CN.svg)

图中只画了浏览和合并。所有客户端都应经过同一个入口。Guard 也会检查部分删除与回收站请求，避免操作与未完成的作业冲突。

## 适合我的图库吗？

当前是候选版，适合一个人管理一套外部图库。独立安装在 Ubuntu 24.04、AMD64、Docker Compose 和 Immich 4.0.0 上做过验证。无需修改 Immich 源码或数据库结构。

- **存储**。图库放在本地磁盘的专用父目录下。Guard 需要移动文件的写权限。图库和 `hold/` 必须位于同一个挂载点，救援副本放在另一个文件系统。照片和数据库仍需独立备份。
- **访问入口**。所有客户端都要经过 HTTPS 反向代理和随附的 Caddy 网关。绕过网关的合并不会被记录。部分不支持的写入会返回 403。
- **文件格式**。支持 JPEG、PNG、WebP、AVIF、HEIC 和 GIF。XMP 采用 `photo.jpg.xmp` 命名。MOV、MP4、M4V 和实况照片有[额外要求](INSTALL.md)，舍弃视频组件前还需要只读查询数据库，核对是否有其他照片引用它。
- **暂不支持**。网络文件系统、多个独立存储根目录、多人托管、Immich 内部上传、编辑过的照片、堆叠照片、隐藏路径及其他程序同时改写文件。原生手机 App 尚未验证。

Guard 只处理你在重复项页面明确提交的合并。它不会替你挑照片、接管普通删除、追溯安装前的操作、阻止其他程序再次下载文件，也不会暂停 Immich 自动清空回收站。

## 不用自己的照片，先试一遍

准备一台可丢弃的 Linux AMD64 测试机，安装 Python 3.11 或更高版本、Docker、Buildx 和支持 `!override` 的 Compose。在解压后的项目目录运行以下命令。测试使用合成文件和模拟的 Immich 接口，无需账号、挂载图库或开放端口。

```sh
python3 -IB tests/layout.py
python3 -IB tests/config.py
python3 -IB tools/build.py
docker pull caddy:2.11.7-alpine
python3 -IB tests/direct.py "local/immich-guard:$(cat VERSION)"
```

## 第一次合并

1. 按[安装指南](INSTALL.md)接入一套独立的 Immich **测试副本**。先预览挂载路径，确认与日常使用的图库和数据库完全分开。
2. 打开**实用工具 → 重复项**，看清两张照片的路径，只处理一组测试照片。保留回收站里的文件。
3. 回到测试实例的 Compose 目录，使用安装指南里定义的 `ig` 函数。找到状态为 `done` 的记录，用它的编号替换下面的 `JOB_UUID`。

   ```sh
   ig jobs
   ig verify JOB_UUID
   ```

4. 重新扫描外部图库。保留的照片应能正常打开，舍弃的那张不会重新出现在时间线上。接入真实照片前，先[练习恢复](OPERATIONS.md)。如果记录显示 `review`，先核对现场，别重复提交。

---

ImmichGuard 是独立的社区项目，与 Immich 官方团队无隶属关系。[MIT 许可证](LICENSE) · [参与开发](CONTRIBUTING.md) · [安全与隐私](SECURITY.md)
