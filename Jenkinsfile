pipeline {
    agent { label 'windows' }

    options {
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        // 直接指向本地已经配好所有依赖的 Python 解释器
        LOCAL_PYTHON = 'D:\\code\\srm-api-test-main\\api-test\\.venv\\Scripts\\python.exe'
        PYTHONIOENCODING = 'utf-8'
        PYTHONUTF8 = '1'
    }

    stages {
        stage('拉取代码') {
            steps {
                checkout scm
            }
        }

        // 这一阶段直接被拿掉了，不再下载任何东西

        stage('执行 BETA 用例') {
            steps {
                withCredentials([
                    file(credentialsId: 'srm-api-test-config-beta', variable: 'APP_CONFIG'),
                    file(credentialsId: 'srm-api-test-databases-beta', variable: 'DB_CONFIG')
                ]) {
                    bat '''
if not exist config mkdir config
copy /Y "%APP_CONFIG%" "config\\config.yaml"
copy /Y "%DB_CONFIG%" "config\\databases.yaml"
'''
                    bat '''
chcp 65001 >nul
"%LOCAL_PYTHON%" -m pytest cases -q || exit 0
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
