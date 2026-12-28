# Web 管理页

此文档是初版记录。当前 React 源码、构建和验收请参阅 [10 管理工作台](10-管理工作台.md)。

saddle/index.html 是随 Python 一起分发的无构建单页，首轮采用原生 JS，未引入 React 编译链。路径扫描后可逐技术创建本地或模型草稿，编辑 JSON，批准或拒绝，再操作已批准能力。浏览器 fragment 中的随机密钥通过 X-Key 传给本机管理接口，同时校验 Origin。不要共享完整 URL。测试 tests/test_store.py 验证临时 Maven 项目、模拟模型、审批、未知字段拒绝与历史回退。
