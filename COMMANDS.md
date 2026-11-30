# 常用运行命令

> 激活 `.venv` 只改变 Python 路径，不会切换目录。
> 执行前提示符必须是：`PS D:\code\srm-api-test-main\api-test>`

如果没激活 `.venv`，把下面的 `python` 换成 `.\.venv\Scripts\python.exe`。

## 1. 运行所有 cases

```powershell
cd D:\code\srm-api-test-main\api-test
python -m pytest cases
```

## 2. 运行所有 cases，带 Allure

```powershell
cd D:\code\srm-api-test-main\api-test
python run.py
```

报告位置：`allure-report/index.html`。

## 3. 运行单个 case

示例：只运行 PDA 库位列表用例。

```powershell
cd D:\code\srm-api-test-main\api-test
python -m pytest "cases/pda/test_position.py::TestPdaPosition::test_查询库位列表" -s -v
```
