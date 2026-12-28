# 参与 Saddle · Contributing

欢迎用中文或英文提交 [Issue](https://github.com/Range5521/Saddle/issues/new/choose)。复现扫描误判、完善文档、补充客户端验证记录都很有帮助。

## 如何反馈

1. 提交前搜索已有问题，注明 Saddle、系统、Python 和相关客户端版本。
2. 扫描误判请附最小目录结构和虚构依赖。规则未生效请说明项目选择、审核状态、触发事件和预期结果。
3. 公开内容请删除密钥、带令牌的工作台链接、真实路径、客户代码和对话。涉及安全问题请先通过[邮件](mailto:552182329@qq.com)私下联系维护者。

## 如何验证修改

从 `main` 创建分支，使用 Python 3.12 或更高版本。在仓库根目录运行测试。

```sh
python -m unittest discover -s tests -v
```

修改前端时在 `frontend` 运行 `npm ci` 和 `npm run build`，检查 `saddle/static` 的构建差异。用隔离的 `SADDLE_HOME` 和示例项目验证，避免改动日常使用的客户端。补充对应的 `docs/` 说明，在 PR 中列出复现步骤、验证结果和未覆盖范围。提交前请阅读[许可条款](LICENSE)，确认有权分享这些内容。

## English

Search existing issues first. Include versions, a minimal synthetic example, expected behavior and actual results. Remove tokens, private code and session URLs. Report security concerns privately to [the maintainer](mailto:552182329@qq.com).

Branch from `main`, run the tests above with Python 3.12+, and rebuild frontend changes with `npm ci` and `npm run build` in `frontend`. Test with a separate `SADDLE_HOME`. Include updated docs and verification results in your PR. Review the [license](LICENSE) before contributing.
