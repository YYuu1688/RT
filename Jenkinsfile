pipeline {
    // 锁定 Windows 节点运行
    agent { label 'windows' }

    options {
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        // 固定使用 beta 环境的凭据
        CONFIG_CREDENTIAL_ID = 'srm-api-test-config-beta'
        DB_CREDENTIAL_ID = 'srm-api-test-databases-beta'
        PYTHON = '.venv\\Scripts\\python.exe'
        PROJECT_DIR = 'api-test'
        PYTHONIOENCODING = 'utf-8'
        PYTHONUTF8 = '1'
    }

    stages {
        stage('拉取代码') {
            steps {
                checkout scm
            }
        }

        stage('准备 Python 环境') {
            steps {
                bat '''
if not exist .venv\\Scripts\\python.exe (
    py -3 -m venv .venv
)
'''
                // 加上国内镜像源和信任主机，解决 SSL 证书报错和下载慢的问题
                bat '"%PYTHON%" -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple'
                bat '"%PYTHON%" -m pip install -r "%PROJECT_DIR%\\requirements.txt" -r "%PROJECT_DIR%\\requirements-dev.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn'
            }
        }

        stage('执行 BETA 用例') {
            steps {
                withCredentials([
                    file(credentialsId: env.CONFIG_CREDENTIAL_ID, variable: 'APP_CONFIG'),
                    file(credentialsId: env.DB_CREDENTIAL_ID, variable: 'DB_CONFIG')
                ]) {
                    // 1. 拷贝配置文件到 api-test/config 目录
                    bat '''
if not exist "%PROJECT_DIR%\\config" mkdir "%PROJECT_DIR%\\config"
copy /Y "%APP_CONFIG%" "%PROJECT_DIR%\\config\\config.yaml"
copy /Y "%DB_CONFIG%" "%PROJECT_DIR%\\config\\databases.yaml"
'''
                    // 2. 进入 api-test 目录并执行 pytest
                    // 注意：这里使用了 cd /d 切换目录，确保能找到你的测试代码
                    bat '''
chcp 65001 >nul
cd /d "%PROJECT_DIR%"
..\\.venv\\Scripts\\python.exe -m pytest -q
'''
                }
            }
        }
    }

    post {
        always {
            // 归档日志和测试报告（如果有生成）
            archiveArtifacts artifacts: "${env.PROJECT_DIR}/logs/**/*.log, ${env.PROJECT_DIR}/reports/**/*.html", allowEmptyArchive: true
            
            // 构建结束后，清理工作区里含敏感信息的配置文件
            bat '''
if exist "%PROJECT_DIR%\\config\\config.yaml" del /F /Q "%PROJECT_DIR%\\config\\config.yaml"
if exist "%PROJECT_DIR%\\config\\databases.yaml" del /F /Q "%PROJECT_DIR%\\config\\databases.yaml"
'''
        }
    }
}