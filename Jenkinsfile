pipeline {
    agent { label 'linux' }
    options { disableConcurrentBuilds() }
    stages {
        stage('Build') {
            steps {
                sh 'dotnet build PaymentQA.csproj -c Release'
                sh 'npm ci'
            }
        }
        stage('Quality') {
            steps {
                sh 'dotnet test PaymentQA.slnx -c Release --collect:"XPlat Code Coverage"'
                sh 'npm audit --omit=dev'
            }
            post {
                always {
                    archiveArtifacts artifacts: 'TestResults/**/*,reports/results.*', allowEmptyArchive: true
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
    }
}
