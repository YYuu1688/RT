pipeline {
    agent any

    // 定义参数，区分运行环境
    parameters {
        choice(name: 'ENV', choices: ['test', 'prod'], description: '选择运行环境')
    }

    stages {
        stage('拉取代码') {
            steps {
                checkout scm
            }
        }

        stage('运行脚本') {
            steps {
                script {
                    if (params.ENV == 'test') {
                        echo "===== 正在执行【测试环境】脚本 ====="
                        // 这里替换为你实际的运行命令，比如 bat 'python test_run.py'
                        bat 'echo 这里执行测试脚本'
                    } else {
                        echo "===== 正在执行【正式环境】脚本 ====="
                        // 正式环境加个手动确认
                        input message: '确认执行正式环境脚本吗？', ok: '确认执行'
                        // 这里替换为你实际的运行命令，比如 bat 'python prod_run.py'
                        bat 'echo 这里执行正式脚本'
                    }
                }
            }
        }
    }
}