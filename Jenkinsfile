pipeline {
    agent { label 'windows' }

    options {
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
    }

    parameters {
        // 定时触发时使用默认值：beta
        choice(name: 'ENV', choices: ['beta', 'prod'], defaultValue: 'beta', description: '选择运行环境')
        // 默认只跑 PC；PDA token 恢复后把默认值改成 cases -q
        string(name: 'PYTEST_ARGS', defaultValue: 'cases/pc -q', description: 'pytest 参数')
    }

    environment {
        // 直接指向本地已经配好所有依赖的 Python 解释器
        LOCAL_PYTHON = 'D:\\code\\srm-api-test-main\\api-test\\.venv\\Scripts\\python.exe'
        // 凭据按环境选择：api-test-config-beta / api-test-config-prod
        CONFIG_CREDENTIAL_ID = "api-test-config-${params.ENV}"
        DB_CREDENTIAL_ID = "api-test-databases-${params.ENV}"
        PYTHONIOENCODING = 'utf-8'
        PYTHONUTF8 = '1'
    }

    stages {
        stage('拉取代码') {
            steps {
                checkout scm
            }
        }

        stage('执行接口用例') {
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
"%LOCAL_PYTHON%" -m pytest %PYTEST_ARGS%
'''
                }
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'logs/**/*.log', allowEmptyArchive: true
            bat '''
if exist "config\\config.yaml" del /F /Q "config\\config.yaml"
if exist "config\\databases.yaml" del /F /Q "config\\databases.yaml"
'''
        }
    }
}
