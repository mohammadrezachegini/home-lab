# DevOps Home Lab Projects

Welcome to my DevOps learning journey. This repository contains hands on projects and implementations that demonstrate my skills and continuous learning in DevOps engineering, cloud infrastructure, and modern software deployment practices.

## About Me

I am a junior DevOps engineer passionate about cloud technologies, automation, and infrastructure as code. This home lab serves as my practical learning environment where I experiment with industry standard tools and best practices. I am actively seeking opportunities to contribute to DevOps teams and grow my expertise in a professional setting.

## How this repository is organized

Organized by purpose, not by tool. Updated November 29, 2026.

```
home-lab/
  00-Infrastructure/          The real lab setup
    scripts/                  Setup scripts, including homelab-setup.sh
    ansible/                  ansible-setup-project, networking, monitoring, registry, DNS
    monitoring/               Prometheus and Grafana stack
  01-DevOps-Projects/         Full end to end DevOps projects
    Job-Board-API-Project/    One project, 2 repos: Job-Board-API plus its ansible-role-dev-toolchain
    Django-GitOps-AWS/
    GitOps-Platform/          Empty for now, Project 01 starts here
    fullstack-gitops-argocd-project/
    microservices-ecommerce-project/
    microservice-ecommerce-python-project/
    nodejs-jenkins-elk-project/
    observability-platform-project/   Just a starter README for now
  02-Cloud-Projects/          Cloud infrastructure projects
    iam-least-privilege-project/
    multi-vpc-networking-project/
  03-Backend-Projects/        Application projects
    Django/                   django-usr-api, Django-ProfilesRESTAPI, Django-Recipe-App-API, library-management-api
    FastAPI/                  fastapi-metrics
    NodeJS/
    Java/
  04-Learning-Labs/           Learning work, grouped by topic
    cloud/                    AWS, GCP, Azure (ARM, Bicep, Pipeline)
    kubernetes/               K8S fundamentals, AWS-EKS
    containers/               Docker
    iac/                      terraform (aws, gcp, k8s, cloud), CloudFormation
    ci-cd/                    GitHubActions, GitLab, Jenkins, gitops-argocd
    automation/               Ansible learning playbooks
    ai/                       Local AI model work
  99-Sandbox/                 Experiments and scratch code, safe to delete
    test-code/
```

Rules that keep it clean: one project, one home, with no copies in two places. Every real project gets a short README. venv, node_modules and .terraform are ignored, see .gitignore. Experiments start in 99-Sandbox and only move to 01, 02 or 03 when they become real projects.

## Featured Projects

### End to End DevOps Projects
* Job Board API Project, in 01-DevOps-Projects/Job-Board-API-Project. One project, 2 repos: the Job-Board-API app plus ansible-role-dev-toolchain, the Ansible role that sets up its dev machine
* Django GitOps on AWS, in 01-DevOps-Projects/Django-GitOps-AWS. Django app deployed on EKS using Terraform, Vault for secrets, and GitOps workflows
* Fullstack GitOps with ArgoCD, in 01-DevOps-Projects/fullstack-gitops-argocd-project
* Microservices Ecommerce, in 01-DevOps-Projects/microservices-ecommerce-project. Helm charts, Jenkinsfile CI CD, and Kubernetes
* Node.js Jenkins and ELK, in 01-DevOps-Projects/nodejs-jenkins-elk-project

### Cloud Infrastructure Projects
* IAM Least Privilege, in 02-Cloud-Projects/iam-least-privilege-project
* Multi VPC Networking, in 02-Cloud-Projects/multi-vpc-networking-project

### Infrastructure and Learning
* Lab setup, Ansible setup project and monitoring stack, in 00-Infrastructure
* Kubernetes fundamentals and EKS, in 04-Learning-Labs/kubernetes
* Terraform for AWS, GCP and Kubernetes, plus Terraform Cloud, in 04-Learning-Labs/iac/terraform
* CI CD examples, in 04-Learning-Labs/ci-cd

## Technologies and Skills

Cloud: AWS, GCP, Azure. Containers and orchestration: Kubernetes, EKS, Docker, Helm. Infrastructure as code: Terraform, CloudFormation, Ansible, ARM and Bicep. CI CD and GitOps: GitHub Actions, Jenkins, GitLab CI CD, ArgoCD, Azure Pipelines. Monitoring: Prometheus, Grafana, Alertmanager, CloudWatch, ELK. Security: Vault, IAM least privilege, Kubernetes RBAC. Applications: Django, FastAPI, Node.js, Java. AI: local LLM deployment with Docker.

## Career Goals

I am actively seeking junior DevOps or Cloud Engineer positions where I can apply and expand my infrastructure automation skills, work with modern cloud native technologies, contribute to CI CD pipeline development, learn from experienced engineers, and grow into a well rounded DevOps professional.

Status: Actively maintained and expanding
Last Updated: November 2026
