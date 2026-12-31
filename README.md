# 家庭电视直播源

## 部署
1. 新建 **Public** 仓库(默认分支 main),上传本目录全部文件(包括 `.github/workflows/update.yml`)。
2. Settings → Actions → General → Workflow permissions → 选 "Read and write permissions"。
3. Actions → update-iptv → Run workflow。几分钟后仓库里出现 `tv.m3u`。

## 订阅地址(填到 Apple TV 播放器里)
- 首选: `https://cdn.jsdelivr.net/gh/用户名/仓库名@main/tv.m3u`
- 备用: `https://raw.githubusercontent.com/用户名/仓库名/main/tv.m3u`

## 日常维护
- 加频道: 编辑 `custom.m3u`
- 加直播源 / 只看本省地方台(`local_keywords`,如 `["湖南","Hunan","长沙","Changsha"]`) / 屏蔽频道: 编辑 `config.json`
- 查看运行结果: `status.txt`

## 在老家本地检测(更准,可选)
在老家一台常开的电脑/树莓派上安装 GitHub self-hosted runner(需有 git、python3、curl),
然后在 Settings → Secrets and variables → Actions → Variables 新建 `RUNNER` = `self-hosted`。
公开仓库使用自托管 runner 有安全风险:请在 Actions 设置中要求所有外部贡献者的 PR 需审批。

仅收录公开可访问的链接,请只添加你有权观看的源。
