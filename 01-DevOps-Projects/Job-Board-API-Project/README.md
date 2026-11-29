# Job Board API Project

Project 00 in the 7 project DevOps portfolio. This is one project made of 2 repos, grouped here so the relationship is clear at a glance.

## The 2 repos

### 1. Job-Board-API, the main project
https://github.com/mohammadrezachegini/Job-Board-API

The Django job board API itself, with its phases, test suite, bootstrap setup and local cloud emulators. Clone it into the Job-Board-API folder in this group.

### 2. ansible-role-dev-toolchain, a part of this project
https://github.com/mohammadrezachegini/ansible-role-dev-toolchain

This Ansible role is NOT a separate project. It is the dev toolchain for Job Board API. It sets up the developer machine this project needs, on macOS with Homebrew: Python, Docker, psql, redis-cli, AWS CLI, LocalStack and awslocal, Azurite, and pre-commit.

Job Board API uses this role in its setup: its bootstrap and requirements file pull the role in, pinned by version (for example dev-toolchain v0.2.2 in the Job Board setup commits), and a correct setup is proven when a second run reports changed=0, meaning the setup is idempotent.

Clone it into the ansible-role-dev-toolchain folder in this group.

## How to clone into this group

Both target folders already exist and are empty, so clone into them with a dot at the end:

```
cd Job-Board-API
git clone https://github.com/mohammadrezachegini/Job-Board-API.git .
cd ../ansible-role-dev-toolchain
git clone https://github.com/mohammadrezachegini/ansible-role-dev-toolchain.git .
```

## Why it is grouped like this

Anyone browsing this folder, including a hiring manager, should see in 10 seconds that the Ansible role exists for the Job Board API, and is not unrelated Ansible learning work. That learning work lives separately in 04-Learning-Labs/automation.
