# CKAD Lab 03: Batch Pipeline

Kubernetes Jobs and CronJobs, including the advanced fields: parallelism, deadlines, automatic cleanup, indexed completions, failure policies and time zones.

Part of my CKAD practice series, run on a K3s home lab. Every object is defined in YAML.

## Progress

| Step | Scenario | Status |
|---|---|---|
| 0 | Setup: `batch` namespace | Done |
| 1 | S1: Parallel Job with limits | Done |
| 2 | S2: Indexed Job | Done |
| 3 | S3: Pod failure policy | Done |
| 4 | S4: CronJob with schedule, time zone and history limits | Done |
| 5 | S5: Fix a broken CronJob | Done |

## Structure

```
03-batch-pipeline/
├── README.md
├── setup/
│   └── 00-namespace.yaml
├── s1/
│   └── 01-process-job.yaml
├── s2/
│   └── 01-shard-job.yaml
├── s3/
│   └── 01-strict-job.yaml
├── s4/
│   └── 01-report-cronjob.yaml
└── s5/
    └── 01-cleanup-cronjob.yaml
```

## Requirements

- A Kubernetes cluster, version 1.31 or newer (`podFailurePolicy` is stable from 1.31)
- `kubectl`

## Run it

```bash
kubectl apply -f setup/
kubectl apply -f s1/
kubectl apply -f s2/
kubectl apply -f s3/   # fails on purpose, see S3
kubectl apply -f s4/
kubectl apply -f s5/
```

## Scenarios

### S1: Parallel Job with limits

Job `process` completes 12 times, 4 pods at a time.

| Field | Value | Effect |
|---|---|---|
| `completions` | 12 | The Job needs 12 successful pods |
| `parallelism` | 4 | At most 4 pods run at once |
| `backoffLimit` | 2 | 2 retries for the whole Job |
| `activeDeadlineSeconds` | 120 | The Job fails if it runs longer than this |
| `ttlSecondsAfterFinished` | 60 | The Job and its pods are deleted 60 seconds after it ends |

```bash
kubectl get job process -n batch -w
```

### S2: Indexed Job

Job `shard` runs 5 pods in parallel. With `completionMode: Indexed`, each pod gets its own number from 0 to 4 in the `JOB_COMPLETION_INDEX` environment variable and prints `Processing shard N`.

```bash
kubectl logs -n batch -l job-name=shard --prefix
kubectl logs -n batch -l job-name=shard,batch.kubernetes.io/job-completion-index=3
```

### S3: Pod failure policy

Job `strict` treats exit code 42 as an error that a retry can't fix. The container exits with 42 on purpose, so this Job is **expected to fail** after one pod.

| Exit code | Result |
|---|---|
| 42 | The whole Job fails immediately, with no retries |
| Any other failure | Retried up to 4 times (`backoffLimit: 4`) |

```bash
kubectl get job strict -n batch -o jsonpath='{range .status.conditions[*]}{.type}{"\t"}{.reason}{"\n"}{end}'
```

### S4: CronJob with schedule, time zone and history limits

CronJob `report` runs at 02:30 every weekday, Vancouver time.

| Field | Value | Effect |
|---|---|---|
| `schedule` | `30 2 * * 1-5` | 02:30, Monday to Friday |
| `timeZone` | `America/Vancouver` | The schedule doesn't depend on the server's time zone |
| `concurrencyPolicy` | `Forbid` | A new run is skipped if the last one is still going |
| `startingDeadlineSeconds` | 300 | A run that is more than 5 minutes late is skipped |
| `successfulJobsHistoryLimit` | 3 | Keeps the last 3 successful Jobs |
| `failedJobsHistoryLimit` | 1 | Keeps the last failed Job |

Run it now, without waiting for the schedule:

```bash
kubectl create job report-manual --from=cronjob/report -n batch
kubectl logs -n batch job/report-manual
```

### S5: Fix a broken CronJob

CronJob `cleanup` runs every 6 hours. The original manifest had two bugs:

| Bug | Fix |
|---|---|
| `apiVersion: batch/v1beta1`, removed in Kubernetes 1.25 | `batch/v1` |
| No `restartPolicy`, so the pod default `Always` applied, which Jobs reject | `restartPolicy: OnFailure` |

```bash
kubectl create job cleanup-manual --from=cronjob/cleanup -n batch
kubectl logs -n batch job/cleanup-manual
```

## Measured results

| What | Result |
|---|---|
| S1: 12 runs of a 5-second task, 4 at a time | 24 seconds |
| S3: pauses between the 4 retries | 10, 20, 40 and 80 seconds |

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| S2: the saved file held a pod list instead of a log | Used `kubectl get pods -L`, which shows a label as a column | `kubectl logs` with `-l`, which filters by label |
| S3: a `jsonpath` query printed nothing | No Job name, so `kubectl` returned a list, and missing fields give no error | Named the Job in the command |

## Clean up

```bash
kubectl delete namespace batch
```
