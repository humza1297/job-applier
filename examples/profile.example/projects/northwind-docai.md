---
slug: northwind-docai
name: Document classification platform
source: (private work — no repo)
confidential: true
context: Northwind Analytics (employer), 2024–present
role: Machine Learning Engineer, owner of the classification pipeline
---
## What it is
A service that classifies incoming insurance documents into 23 types so they can be routed to the right team.

## What the candidate did
- Set up the baseline with GPT-4, then benchmarked 6 open models; shipped a fine-tuned DeBERTa at equal accuracy.
- Built the evaluation harness (accuracy, cost, latency) and the 3,000-document benchmark.

## Stack
Python, PyTorch, Hugging Face Transformers, FastAPI, Docker, AWS ECS/S3, MLflow

## Results
- 12x lower cost than the GPT-4 baseline at equal macro-F1 (0.94)
- p95 latency 3.1s → 0.9s

## Resume-ready bullets
- Built a document classification service that matched the GPT-4 baseline at **12x lower cost**.

## Skills evidenced
Python, PyTorch, LLM evaluation, AWS, Docker, FastAPI, MLflow

## Not the candidate's work
- The upstream OCR service (platform team).
