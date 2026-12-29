pipeline {
    agent { label 'linux' }
    options { disableConcurrentBuilds() }
    stages {
        stage('Build') {
            steps {
                    sh 'dotnet build PaymentQA.csproj -c Release -warnaserror'
                sh 'npm ci'
            }
        }
        stage('Quality') {
            steps {
                sh 'dotnet test PaymentQA.slnx -c Release --collect:"XPlat Code Coverage"'
                sh 'dotnet list PaymentQA.slnx package --vulnerable --include-transitive'
                sh 'npm audit --omit=dev'
            }
            post {
                always {
                    archiveArtifacts artifacts: 'tests/TestResults/**/*,reports/results.*', allowEmptyArchive: true
                }
            }
        }
        stage('API regression') {
            steps { sh 'npm run ci' }
            post {
                always {
                    junit 'reports/results.xml'
                    archiveArtifacts artifacts: 'reports/results.*', allowEmptyArchive: true
                }
            }
        }
        stage('Dummy bank') {
            steps {
                dir('dummy-bank') {
                    sh 'npm ci'
                    sh 'npm run build'
                    sh 'npm run test:negative'
                }
            }
        }
        stage('Dummy bank security') {
            steps {
                dir('dummy-bank') {
                    sh 'npm run test:security'
                }
            }
        }
        stage('Dummy bank accessibility') {
            steps {
                dir('dummy-bank') {
                    sh 'npx playwright install --with-deps chromium'
                    sh 'npm run test:accessibility'
                }
            }
        }
        stage('Dummy bank negative E2E') {
            steps {
                dir('dummy-bank') {
                    sh 'npm run test:e2e'
                }
            }
            post {
                always {
                    junit 'dummy-bank/test-results/results.xml'
                    archiveArtifacts artifacts: 'dummy-bank/test-results/**/*', allowEmptyArchive: true
                }
            }
        }
    }
}
