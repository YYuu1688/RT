pipeline {
    // 锁定 Windows 节点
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
                bat '"%PYTHON%" -m pip install --upgrade pip'
                bat '"%PYTHON%" -m pip install -r requirements.txt -r requirements-dev.txt'
            }
        }

        stage('执行 BETA 用例') {
            steps {
                withCredentials([
                    file(credentialsId: env.CONFIG_CREDENTIAL_ID, variable: 'APP_CONFIG'),
                    file(credentialsId: env.DB_CREDENTIAL_ID, variable: 'DB_CONFIG')
                ]) {
                    // 拷贝配置文件
                    bat '''
if not exist config mkdir config
copy /Y "%APP_CONFIG%" "config\\config.yaml"
copy /Y "%DB_CONFIG%" "config\\databases.yaml"
'''
                    // 执行测试用例（去掉冗余参数，直接跑）
                    bat '''
chcp 65001 >nul
"%PYTHON%" -m pytest cases -q
'''
                }
            }
        }
    }

    post {
        always {
            // 归档日志和测试报告
            archiveArtifacts artifacts: 'logs/**/*.log, reports/**/*.html', allowEmptyArchive: true
            
            // 清理敏感配置文件
            bat '''
if exist "config\\config.yaml" del /F /Q "config\\config.yaml"
if exist "config\\databases.yaml" del /F /Q "config\\databases.yaml"
'''
        }
    }
}