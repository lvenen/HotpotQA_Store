# GitHub 推送说明

目标仓库：

```text
https://github.com/lvenen/HotpotQA.git
```

本项目包含 `data/raw/train.parquet`，单文件超过 GitHub 普通仓库 100MB 限制，必须使用 Git LFS。

## 推送步骤

```powershell
git init
git lfs install
git lfs track "data/raw/*.parquet"
git add .gitattributes .gitignore
git add .
git commit -m "Build MongoDB Flask HotpotQA knowledge base"
git branch -M main
git remote add origin https://github.com/lvenen/HotpotQA.git
git push -u origin main
```

如果 `origin` 已存在：

```powershell
git remote set-url origin https://github.com/lvenen/HotpotQA.git
git push -u origin main
```

## 认证说明

GitHub 不支持使用账号密码直接推送代码。请使用 GitHub Personal Access Token，或先执行：

```powershell
gh auth login
```

再执行 `git push`。
