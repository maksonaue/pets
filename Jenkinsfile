pipeline {
    agent {
        kubernetes {
            yaml '''
                apiVersion: v1
                kind: Pod
                spec:
                  containers:
                  - name: tools
                    image: alpine/k8s:1.27.4
                    command: ['cat']
                    tty: true
                    resources:
                      requests:
                        cpu: "100m"
                        memory: "128Mi"
                  - name: mysql-test
                    image: mysql:8.0
                    env:
                    - name: MYSQL_ROOT_PASSWORD
                      value: disposable-ci-only
                    resources:
                      requests:
                        cpu: "100m"
                        memory: "256Mi"
                      limits:
                        memory: "768Mi"
                  - name: jnlp
                    image: jenkins/inbound-agent:latest
                    args: ['$(JENKINS_SECRET)', '$(JENKINS_NAME)']
                    resources:
                      requests:
                        cpu: "50m"
                        memory: "256Mi"
            '''
        }
    }

    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timeout(time: 20, unit: 'MINUTES')
    }

    parameters {
        choice(
            name: 'DUMP_FILE',
            choices: ['pets-5.sql', 'pets-4.sql'],
            description: '5 животных — SUCCESS; 4 — FAILURE'
        )
    }

    environment {
        KUBECONFIG = credentials('kubeconfig-secret-id')
    }

    stages {
        stage('Checkout GitHub') {
            steps {
                container('tools') {
                    checkout scm
                    sh 'git -c safe.directory="$WORKSPACE" log -1 --oneline'
                    script {
                        if (!(params.DUMP_FILE in ['pets-5.sql', 'pets-4.sql'])) {
                            error('Недопустимое имя дампа')
                        }
                    }
                    echo "Проверяем дамп: db/${params.DUMP_FILE}"
                }
            }
        }

        stage('Restore dump and check Pet') {
            steps {
                container('mysql-test') {
                    withEnv([
                        'MYSQL_PWD=disposable-ci-only',
                        "SELECTED_DUMP=${params.DUMP_FILE}"
                    ]) {
                        sh '''
                            set -eu
                            test -s "db/$SELECTED_DUMP"

                            echo "Ожидаем тестовую MySQL..."
                            attempt=0
                            until mysql --protocol=TCP -h 127.0.0.1 -u root -Nse 'SELECT 1' >/dev/null 2>&1
                            do
                                attempt=$((attempt + 1))
                                if [ "$attempt" -ge 120 ]; then
                                    echo "ERROR: тестовая MySQL не запустилась"
                                    exit 1
                                fi
                                sleep 2
                            done

                            echo "Восстанавливаем выбранный дамп..."
                            mysql --protocol=TCP -h 127.0.0.1 -u root < "db/$SELECTED_DUMP"

                            count=$(mysql --protocol=TCP -h 127.0.0.1 -u root -Nse 'SELECT COUNT(*) FROM pets.Pet;')
                            case "$count" in
                                ''|*[!0-9]*)
                                    echo "ERROR: не удалось получить число животных"
                                    exit 1
                                    ;;
                            esac

                            echo "Минимум животных: 5"
                            echo "В дампе найдено: $count"

                            if [ "$count" -lt 5 ]; then
                                echo "ERROR: животных меньше 5. Деплой остановлен."
                                exit 1
                            fi

                            echo "Проверка Pet пройдена."
                        '''
                    }
                }
            }
        }

        stage('Check Kubernetes') {
            steps {
                container('tools') {
                    sh 'kubectl get nodes'
                    sh 'kubectl get namespaces'
                }
            }
        }

        stage('Test Database Connection') {
            steps {
                container('tools') {
                    sh '''
                        set -eu
                        nslookup mysql-check.default.svc.cluster.local
                        timeout 10 bash -c 'echo > /dev/tcp/mysql-check.default.svc.cluster.local/3306'
                    '''
                }
            }
        }

        stage('Test Frontend') {
            steps {
                container('tools') {
                    script {
                        echo "Проверка доступности фронтенда..."

                        // Сначала проверяем, что сервис существует
                        def serviceCheck = sh(script: "kubectl get service crud-backend-svc -n default -o jsonpath='{.spec.clusterIP}' 2>/dev/null", returnStdout: true).trim()
                        if (serviceCheck == "") {
                            echo "Сервис crud-backend-svc не найден"
                            error("Фронтенд сервис недоступен! Деплой остановлен.")
                        }

                        // Проверяем External IP сервиса LoadBalancer
                        def externalIP = sh(script: "kubectl get service crud-backend-svc -n default -o jsonpath='{.status.loadBalancer.ingress[0].ip}' 2>/dev/null", returnStdout: true).trim()
                        if (externalIP == "") {
                            echo "External IP еще не назначен LoadBalancer'у, ждем..."
                            sleep(time: 30, unit: "SECONDS")
                            externalIP = sh(script: "kubectl get service crud-backend-svc -n default -o jsonpath='{.status.loadBalancer.ingress[0].ip}' 2>/dev/null", returnStdout: true).trim()
                        }

                        if (externalIP != "") {
                            echo "LoadBalancer External IP: ${externalIP}"
                            def frontendStatus = sh(script: "curl -sSf http://${externalIP}:80 -m 10 -o /dev/null -w 'HTTP Code: %{http_code}'", returnStatus: true)

                            if (frontendStatus == 0) {
                                echo "Фронтенд доступен по External IP"
                            } else {
                                echo "Фронтенд недоступен по External IP. Код ошибки: ${frontendStatus}"
                                // Проверяем поды приложения
                                sh 'kubectl get pods -n default -l app=crud-backend -o wide'
                                sh 'kubectl describe service crud-backend-svc -n default'
                                error("Фронтенд недоступен! Деплой остановлен.")
                            }
                        } else {
                            echo "External IP не назначен, проверяем через ClusterIP..."
                            def clusterIP = sh(script: "kubectl get service crud-backend-svc -n default -o jsonpath='{.spec.clusterIP}'", returnStdout: true).trim()
                            def clusterPort = sh(script: "kubectl get service crud-backend-svc -n default -o jsonpath='{.spec.ports[0].port}'", returnStdout: true).trim()

                            // Тестируем через ClusterIP изнутри кластера
                            def internalTest = sh(script: "curl -sSf http://${clusterIP}:${clusterPort}/health -m 10 2>/dev/null || curl -sSf http://${clusterIP}:${clusterPort} -m 10 -o /dev/null", returnStatus: true)

                            if (internalTest == 0) {
                                echo "Фронтенд доступен через ClusterIP (${clusterIP}:${clusterPort})"
                            } else {
                                echo "Фронтенд недоступен через ClusterIP"
                                sh 'kubectl get pods -n default -l app=crud-backend -o wide'
                                sh 'kubectl describe service crud-backend-svc -n default'
                                error("Фронтенд недоступен! Деплой остановлен.")
                            }
                        }
                    }
                }
            }
        }

        stage('Deploy Application') {
            steps {
                container('tools') {
                    echo "Деплой приложения..."

                    // Деплой в namespace - default
                    sh 'kubectl set image deployment/crud-backend crud-backend=maksos17/pet-web:k8s-v1 -n default'

                    // Проверка результата деплоя
                    echo "Проверяем статус деплоя..."
                    sh 'kubectl rollout status deployment/crud-backend -n default --timeout=120s'
                    sh 'kubectl get deployments -n default'

                    // Проверяем, что поды действительно запущены
                    script {
                        // Получаем правильный selector из deployment
                        def deploymentSelector = sh(script: 'kubectl get deployment crud-backend -n default -o jsonpath="{.spec.selector.matchLabels}" | grep -o \'"app":"[^"]*"\' | cut -d\'"\' -f4', returnStdout: true).trim()
                        echo "Deployment selector: app=${deploymentSelector}"

                        def podCount = sh(script: "kubectl get pods -n default -l app=${deploymentSelector} --no-headers | wc -l", returnStdout: true).trim()
                        echo "Количество подов приложения: ${podCount}"

                        if (podCount.toInteger() == 0) {
                            echo "Поды приложения не найдены!"
                            sh 'kubectl get pods -n default'
                            echo "Проверяем все поды приложения без фильтра:"
                            sh 'kubectl get pods -n default | grep crudback || echo "Нет подов с именем crudback"'
                            error("Деплой неуспешен - поды приложения не запущены!")
                        } else {
                            echo "Найдено ${podCount} подов приложения"
                            sh "kubectl get pods -n default -l app=${deploymentSelector} -o wide"
                        }
                    }
                }
            }
        }

        stage('Final Health Check') {
            steps {
                container('tools') {
                    script {
                        echo "Финальная проверка работоспособности..."

                        // Получаем правильный selector из deployment
                        def deploymentSelector = sh(script: 'kubectl get deployment crud-backend -n default -o jsonpath="{.spec.selector.matchLabels}" | grep -o \'"app":"[^"]*"\' | cut -d\'"\' -f4', returnStdout: true).trim()

                        // Проверяем статус подов
                        def readyPods = sh(script: "kubectl get pods -n default -l app=${deploymentSelector} -o jsonpath='{.items[*].status.containerStatuses[*].ready}' | grep -o true | wc -l", returnStdout: true).trim()
                        def totalPods = sh(script: "kubectl get pods -n default -l app=${deploymentSelector} --no-headers | wc -l", returnStdout: true).trim()

                        echo "Готовых подов: ${readyPods}/${totalPods}"

                        if (readyPods.toInteger() != totalPods.toInteger() || totalPods.toInteger() == 0) {
                            echo "Не все поды готовы к работе!"
                            sh "kubectl describe pods -n default -l app=${deploymentSelector}"
                            error("Деплой неуспешен - не все поды готовы!")
                        } else {
                            echo "Все поды готовы к работе"
                        }
                    }
                }
            }
        }
    }

    post {
        always {
            echo "Пайплайн завершён"
            container('tools') {
                // Собираем диагностическую информацию
                echo "=== ДИАГНОСТИЧЕСКАЯ ИНФОРМАЦИЯ ==="
                sh 'kubectl get all -n default || true'
                sh 'kubectl get events -n default --sort-by=".lastTimestamp" | tail -10 || true'
            }
        }
        success {
            echo "Деплой успешно завершен!"
        }
        failure {
            echo "Деплой завершился с ошибками"
            container('tools') {
                // Дополнительная диагностика при ошибке
                echo "=== ДИАГНОСТИКА ОШИБОК ==="
                sh 'kubectl get pods -n default -o wide || true'
                sh 'kubectl describe deployment crud-backend -n default || true'
                sh 'kubectl logs -l app=crud-backend -n default --tail=50 || true'
            }
        }
        unstable {
            echo "Деплой завершился с предупреждениями"
        }
    }
}
