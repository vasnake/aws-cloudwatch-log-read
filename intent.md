# machine generated

# Project intent

My primary goal for **aclorf** is to give AI agents such as Codex read-only access to logs from AWS CloudWatch log groups I select.

## Why I need it

I can read logs and manage CloudWatch log groups. The AI agents I work with cannot reach AWS endpoints under their security rules.
Sometimes agents need log output to help me with a task. For example, when we develop Airflow DAGs, I want agents to be able to inspect task logs from our Amazon MWAA environment.

## Access boundaries

I want to choose which log groups agents can read without sharing my AWS credentials. Agents should be able to inspect logs without gaining permission to change logs or manage log groups.

## Secondary goals

I want to gain hands-on experience developing modern AI tools by building aclorf as a Model Context Protocol (MCP) server.
I also want to automate log retrieval so agents can investigate failures without me having to find and copy the relevant log lines into each conversation.
