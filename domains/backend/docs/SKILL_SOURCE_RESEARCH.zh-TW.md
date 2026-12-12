# 後端 Skill 來源評估

查核日期：2026-12-12。六個後端 Skill 中，gRPC 與 Modulith 採用下載後調整的固定版本；其餘保留依公開文件編寫的本地指引。選擇標準為技術與版本相符、來源可追溯、支援目前執行環境，以及不強制修改使用者環境。這是針對已查到候選的判斷，不代表已證明全球最佳。

| 範圍 | 查核候選 | 決策 |
|---|---|---|
| Spring Boot | [GitHub Awesome Copilot java-springboot](https://github.com/github/awesome-copilot/tree/661f6a79af554bc8dde726805b757a35b3a6224a/skills/java-springboot)，MIT；[Spring Testing Skills](https://github.com/spring-ai-community/spring-testing-skills)，Apache-2.0 | 前者範圍包含額外的 JPA、訊息和架構偏好，後者主要處理測試；採自行編寫的版本感知指引，並連結 Spring 官方文件。 |
| Modulith、jMolecules、ArchUnit | [Plinth Spring Modulith](https://github.com/jabrena/plinth/tree/f62baf1c56dde5afa63927cba5d03e067b5c53a6/skills/305-frameworks-spring-boot-modulith)，Apache-2.0 | 採用以 Boot 4 為基準的模組邊界、named interface 和模組測試做法；保留 jMolecules、ArchUnit 指引。依目標專案版本與建置工具驗證，不強制 Maven 或固定版本。 |
| Flamingock | [Flamingock 官方套件](https://github.com/flamingock/flamingock-skills/tree/67d83e68814443ef049d8c43679f82cdd5822288)，各入口標示 Apache-2.0 | 官方套件涵蓋 onboarding、不同目標系統及變更，但內含多個入口和版本解析腳本。採自行編寫的單一入口並連結固定快照，以實際安裝版本的官方文件確認細節；沒有複製或執行上游腳本。 |
| gRPC Java | [Awesome Copilot Protobuf/gRPC API Review](https://github.com/github/awesome-copilot/tree/661f6a79af554bc8dde726805b757a35b3a6224a/skills/protobuf-grpc-api-review)，MIT | 採用合約審查流程與兩份參考文件，區分 binary wire、ProtoJSON、生成 API 和執行行為；保留 Java／Spring 整合指引，不另設與本地審查流程衝突的 verdict 或嚴重度規則。 |
| MapStruct | [Amplicode mapper-creator](https://github.com/Amplicode/spring-skills/tree/bf19b3c41423a81dd5c2870c407110df846b56b7/skills/mapper-creator) | 候選要求 Amplicode MCP 和安裝流程；採自行編寫的獨立指引並參考 MapStruct 官方文件。 |
| Spring Data MongoDB | [Spring Data MongoDB 候選](https://github.com/claude-dev-suite/claude-dev-suite/tree/299af86d41e5ef9f2dccd1da9da314631c773657/skills/databases/spring-data-mongodb)，MIT | 候選假設特定文件 MCP，範例使用舊式設定；採自行編寫的版本感知指引並參考官方文件。 |

兩個採用的上游 Skill 已掃描，保留授權檔並記錄調整範圍，未匯入上游執行腳本。來源清單與維護資訊見 [sources.json](../sources.json) 和 [SKILLS_MANIFEST.md](../SKILLS_MANIFEST.md)。部署到 VS Code 仍需依根目錄說明建置並安裝 backend plugin。
