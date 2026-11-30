// Jenkins 流水线：Windows 构建节点
// 需要在 Jenkins Credentials 中创建两个 Secret File：
//   srm-api-test-config-<env>     内容为 config/config.yaml
//   srm-api-test-databases-<env>  内容为 config/databases.yaml
// <env> 取 parameters.ENV，例如 beta / prod。

pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
    }

    parameters {
        choice(name: 'ENV', choices: ['beta', 'prod'], description: '运行环境，对应 config.yaml 的 environments.<env>')
        string(name: 'PYTEST_ARGS', defaultValue: 'cases -q', description: 'pytest 参数，例如 cases -q 或 cases -m smoke -q')
    }

    environment {
        CONFIG_CREDENTIAL_ID = "srm-api-test-config-${params.ENV}"
        DB_CREDENTIAL_ID = "srm-api-test-databases-${params.ENV}"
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

        stage('正式环境确认') {
            when {
                expression { params.ENV == 'prod' }
            }
            steps {
                input message: '确认在正式环境执行全部用例吗？', ok: '确认执行'
            }
        }

        stage('执行用例') {
            steps {
                withCredentials([
                    file(credentialsId: env.CONFIG_CREDENTIAL_ID, variable: 'APP_CONFIG'),
                    file(credentialsId: env.DB_CREDENTIAL_ID, variable: 'DB_CONFIG')
                ]) {
                    bat '''
if not exist config mkdir config
copy /Y "%APP_CONFIG%" "config\\config.yaml"
copy /Y "%DB_CONFIG%" "config\\databases.yaml"
'''
                    bat '''
chcp 65001 >nul
"%PYTHON%" -m pytest %PYTEST_ARGS%
'''
                }
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'logs/**/*.log', allowEmptyArchive: true
            // 构建结束后清理含凭据的配置文件
            bat '''
if exist "config\\config.yaml" del /F /Q "config\\config.yaml"
if exist "config\\databases.yaml" del /F /Q "config\\databases.yaml"
'''
        }
    }
}
