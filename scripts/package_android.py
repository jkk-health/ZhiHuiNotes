"""Archive Android sources, the current signed APK, Web dist and offline wheels."""
from package_common import OUTPUT, release_payload, required_files, source_tree, version, write_archive

DOCS = (
    'README.md', '.gitignore', 'PRODUCT.md', 'DESIGN.md', '.impeccable/design.json',
    'docs/13-安卓个人版使用与构建.md', 'docs/14-学习模块与开源借鉴.md',
    'docs/15-技能选用与界面验收.md', 'docs/16-毛玻璃界面改版与验收.md',
    'docs/17-个性化与紧凑界面.md', 'docs/18-教务登录导入与1.4.0更新.md',
    'docs/19-玻璃同构极简界面与布局面板.md', 'docs/20-课表适配与内置教室数据.md',
    'docs/21-1.6.0知识管理与学习闭环更新.md',
)
EVIDENCE_PREFIXES = (
    'android-', 'personal-', 'study-', 'glass-', 'preferences-', 'settings-fold-',
    'school-import-', 'classroom-apk-', 'user-layout-',
)


def package():
    current = version()
    files = list(release_payload(current))
    files.extend(required_files(DOCS))
    files.extend(source_tree('frontend'))
    files.extend(source_tree('scripts'))
    files.extend((name, file) for name, file in source_tree('docs/evidence')
                 if file.name.startswith(EVIDENCE_PREFIXES))
    write_archive(OUTPUT / f'智汇笔记-安卓个人版源码-{current}.zip', '智汇笔记-安卓个人版', files)


if __name__ == '__main__':
    package()
