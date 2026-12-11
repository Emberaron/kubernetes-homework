# Kubernetes homework: two-tier web application

Neptun code: HC1KDW. Namespace: `hc1kdw`. Helm chart: `HC1KDWHW`.

## 1. Application overview

A two-tier web application running in the `hc1kdw` namespace of a Kubernetes cluster.

- **Nginx frontend** (`nginx-frontend`): serves a static HTML page and forwards `/api/*` and `/health` to the Python backend. The Nginx configuration and the HTML page come from the `nginx-config` ConfigMap.
- **Python backend** (`python-backend`): a Flask application with four endpoints. It runs with 2 to 5 replicas controlled by an HPA.
- **Load generator** (`python-load-generator`): the same Python image started with `APP_MODE=load-generator`. It sends batches of `/api/compute` requests to the backend Service. Its parameters come from the `load-generator-config` ConfigMap.

| Endpoint | Description |
| --- | --- |
| `/api/message` | Returns a simple JSON message |
| `/api/info` | Returns the hostname and the version of the backend instance |
| `/api/compute?seconds=N` | Counts prime numbers for `N` seconds (default 1, maximum 15) |
| `/health` | Returns HTTP 200, used by the readiness and liveness probes |

## 2. Architecture

```mermaid
flowchart LR
    client[Browser / HTTP client] -->|NodePort 30973| nginxsvc
    subgraph ns[Namespace hc1kdw]
        nginxsvc[Service nginx-frontend<br>NodePort, port 80] --> nginx[Deployment nginx-frontend<br>1 replica]
        nginxcm[ConfigMap nginx-config] -. volume .-> nginx
        nginx -->|http://python-backend:8230| pysvc[Service python-backend<br>ClusterIP, 8230 to 5000]
        pysvc --> py[Deployment python-backend<br>2 to 5 replicas]
        hpa[HPA python-hpa<br>CPU target 50%] -. scales .-> py
        lg[Deployment python-load-generator<br>1 replica] -->|/api/compute| pysvc
        lgcm[ConfigMap load-generator-config] -. envFrom .-> lg
    end
```

Nginx and the load generator both reach the backend through the Service DNS name `python-backend`, never through Pod IP addresses. The load generator calls the backend Service directly, independently of Nginx.

The two ports chosen for this deployment are 8230 (backend Service port) and 30973 (frontend NodePort). Neither was used by another Service on the shared cluster.

## 3. Docker image creation

The backend and the load generator use the same image. The mode is selected with the `APP_MODE` environment variable (`server` or `load-generator`).

```bash
docker build -t emberaron/python-homework:1.0 python-app
docker push emberaron/python-homework:1.0
```

The image is public on Docker Hub and the cluster nodes pull it from there.

Local test of the two modes:

```bash
docker network create hw
docker run -d --name python-backend --network hw emberaron/python-homework:1.0
docker run --rm --network hw -e APP_MODE=load-generator -e BACKEND_URL=http://python-backend:5000 -e REQUEST_INTERVAL=1 -e COMPUTE_DURATION=2 -e CONCURRENT_REQUESTS=2 emberaron/python-homework:1.0
```

## 4. Kubernetes deployment

The plain manifests are in the `k8s` directory.

```bash
kubectl create namespace hc1kdw
kubectl apply -f k8s/
kubectl get all -n hc1kdw
```

| Manifest | Resource |
| --- | --- |
| `python-deployment.yaml` | Deployment `python-backend`, 2 replicas, port 5000, `APP_MODE=server`, readiness and liveness probe on `/health` |
| `python-service.yaml` | ClusterIP Service `python-backend`, port 8230, target port 5000 |
| `python-hpa.yaml` | HPA `python-hpa`, 2 to 5 replicas, 50% CPU utilization |
| `nginx-configmap.yaml` | ConfigMap `nginx-config` with `nginx.conf` and `index.html` |
| `nginx-deployment.yaml` | Deployment `nginx-frontend`, 1 replica, port 80, ConfigMap mounted into the container |
| `nginx-service.yaml` | NodePort Service `nginx-frontend`, port 80, node port 30973 |
| `load-generator-configmap.yaml` | ConfigMap `load-generator-config` |
| `load-generator-deployment.yaml` | Deployment `python-load-generator`, 1 replica, `APP_MODE=load-generator`, ConfigMap loaded with `envFrom` |

The `nginx-config` ConfigMap is generated from the files in the `nginx` directory:

```bash
kubectl create configmap nginx-config -n hc1kdw --from-file=nginx.conf=nginx/nginx.conf --from-file=index.html=nginx/index.html --dry-run=client -o yaml > k8s/nginx-configmap.yaml
```

The frontend is available at `http://<KUBERNETES-NODE-IP>:30973`.

### Deployment on the cluster

All outputs in this document were captured on 2026-12-11 on the course cluster (Kubernetes v1.30.14, one control-plane and four worker nodes, metrics-server installed). `10.254.0.88` is the internal IP address of `node-1`.

For the first run the load-generator ConfigMap was applied with the low-load values of section 5, so that the application starts with two idle backend replicas.

```
$ kubectl create namespace hc1kdw
namespace/hc1kdw created

$ sed -e 's/REQUEST_INTERVAL: "1"/REQUEST_INTERVAL: "30"/' -e 's/COMPUTE_DURATION: "5"/COMPUTE_DURATION: "1"/' -e 's/CONCURRENT_REQUESTS: "3"/CONCURRENT_REQUESTS: "1"/' k8s/load-generator-configmap.yaml | kubectl apply -f -
configmap/load-generator-config created

$ kubectl apply -f k8s/nginx-configmap.yaml -f k8s/python-deployment.yaml -f k8s/python-service.yaml -f k8s/python-hpa.yaml -f k8s/nginx-deployment.yaml -f k8s/nginx-service.yaml -f k8s/load-generator-deployment.yaml
configmap/nginx-config created
deployment.apps/python-backend created
service/python-backend created
horizontalpodautoscaler.autoscaling/python-hpa created
deployment.apps/nginx-frontend created
service/nginx-frontend created
deployment.apps/python-load-generator created

$ kubectl rollout status deployment/python-backend -n hc1kdw --timeout=180s
Waiting for deployment "python-backend" rollout to finish: 0 of 2 updated replicas are available...
Waiting for deployment "python-backend" rollout to finish: 1 of 2 updated replicas are available...
deployment "python-backend" successfully rolled out

$ kubectl get all -n hc1kdw -o wide
NAME                                         READY   STATUS    RESTARTS   AGE   IP             NODE     NOMINATED NODE   READINESS GATES
pod/nginx-frontend-77bf8d9c99-zfdc7          1/1     Running   0          21s   10.244.1.214   node-1   <none>           <none>
pod/python-backend-57cccf4846-mz6vf          1/1     Running   0          22s   10.244.3.60    node-3   <none>           <none>
pod/python-backend-57cccf4846-pdqw6          1/1     Running   0          22s   10.244.2.161   node-2   <none>           <none>
pod/python-load-generator-6fff9c4dbd-n4rnp   1/1     Running   0          20s   10.244.3.64    node-3   <none>           <none>

NAME                     TYPE        CLUSTER-IP       EXTERNAL-IP   PORT(S)        AGE   SELECTOR
service/nginx-frontend   NodePort    10.108.221.117   <none>        80:30973/TCP   21s   app=nginx-frontend
service/python-backend   ClusterIP   10.96.198.205    <none>        8230/TCP       22s   app=python-backend

NAME                                    READY   UP-TO-DATE   AVAILABLE   AGE   CONTAINERS              IMAGES                          SELECTOR
deployment.apps/nginx-frontend          1/1     1            1           22s   nginx                   nginx:1.27                      app=nginx-frontend
deployment.apps/python-backend          2/2     2            2           22s   python-backend          emberaron/python-homework:1.0   app=python-backend
deployment.apps/python-load-generator   1/1     1            1           20s   python-load-generator   emberaron/python-homework:1.0   app=python-load-generator

NAME                                               DESIRED   CURRENT   READY   AGE   CONTAINERS              IMAGES                          SELECTOR
replicaset.apps/nginx-frontend-77bf8d9c99          1         1         1       22s   nginx                   nginx:1.27                      app=nginx-frontend,pod-template-hash=77bf8d9c99
replicaset.apps/python-backend-57cccf4846          2         2         2       22s   python-backend          emberaron/python-homework:1.0   app=python-backend,pod-template-hash=57cccf4846
replicaset.apps/python-load-generator-6fff9c4dbd   1         1         1       20s   python-load-generator   emberaron/python-homework:1.0   app=python-load-generator,pod-template-hash=6fff9c4dbd

NAME                                             REFERENCE                   TARGETS              MINPODS   MAXPODS   REPLICAS   AGE
horizontalpodautoscaler.autoscaling/python-hpa   Deployment/python-backend   cpu: <unknown>/50%   2         5         2          22s

$ kubectl get configmap -n hc1kdw
NAME                    DATA   AGE
kube-root-ca.crt        1      23s
load-generator-config   4      23s
nginx-config            2      23s
```

## 5. Load generation

In `load-generator` mode the application reads its configuration from environment variables, sends `CONCURRENT_REQUESTS` parallel requests to `BACKEND_URL/api/compute?seconds=COMPUTE_DURATION` with a `ThreadPoolExecutor`, waits for the answers, sleeps `REQUEST_INTERVAL` seconds and repeats this forever. Every answer and every connection error is logged.

| Parameter | Description | Initial value |
| --- | --- | --- |
| `BACKEND_URL` | Python backend Service URL | `http://python-backend:8230` |
| `REQUEST_INTERVAL` | Delay between request batches, in seconds | `1` |
| `COMPUTE_DURATION` | Duration of each calculation, in seconds | `5` |
| `CONCURRENT_REQUESTS` | Number of simultaneous requests per batch | `3` |

Environment variables populated from a ConfigMap are not updated in a running container, so the Deployment is restarted after the ConfigMap is changed:

```bash
kubectl apply -f k8s/load-generator-configmap.yaml
kubectl rollout restart deployment/python-load-generator -n hc1kdw
```

### Load experiments

| Experiment | `REQUEST_INTERVAL` | `COMPUTE_DURATION` | `CONCURRENT_REQUESTS` | CPU utilization reported by the HPA | Backend replicas |
| --- | --- | --- | --- | --- | --- |
| Low load | 30 | 1 | 1 | 1% to 17% | 2 |
| Medium load | 10 | 2 | 2 | 102% on two replicas, then 12% to 44% on five | 2 → 4 → 5 |
| High load | 1 | 10 | 10 | 295% to 446% on five replicas | 5 (maximum) |

The backend requests only 100m CPU and the target is 50%, so the HPA is very sensitive: the medium load is already enough to reach five replicas, but there the utilization stays below the target. Under the high load every backend Pod runs close to its 500m limit and the utilization stays far above the target even with five replicas. The outputs of the three runs are in sections 6 and 7.

With the initial values (1 / 5 / 3) the backend also scales to five replicas, see the Helm installation in section 9.

### Changing the load-generator configuration (high-load run)

```
$ sed -i -E 's/(REQUEST_INTERVAL: )"[0-9]+"/\1"1"/; s/(COMPUTE_DURATION: )"[0-9]+"/\1"10"/; s/(CONCURRENT_REQUESTS: )"[0-9]+"/\1"10"/' k8s/load-generator-configmap.yaml

$ grep -A5 '^data:' k8s/load-generator-configmap.yaml
data:
  BACKEND_URL: "http://python-backend:8230"
  REQUEST_INTERVAL: "1"
  COMPUTE_DURATION: "10"
  CONCURRENT_REQUESTS: "10"

$ kubectl apply -f k8s/load-generator-configmap.yaml
configmap/load-generator-config configured

$ kubectl rollout restart deployment/python-load-generator -n hc1kdw
deployment.apps/python-load-generator restarted

$ kubectl rollout status deployment/python-load-generator -n hc1kdw --timeout=120s
Waiting for deployment spec update to be observed...
Waiting for deployment "python-load-generator" rollout to finish: 0 out of 1 new replicas have been updated...
Waiting for deployment "python-load-generator" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "python-load-generator" rollout to finish: 1 old replicas are pending termination...
deployment "python-load-generator" successfully rolled out

$ kubectl exec deployment/python-load-generator -n hc1kdw -- env | grep -E 'REQUEST_INTERVAL|COMPUTE_DURATION|CONCURRENT_REQUESTS'
CONCURRENT_REQUESTS=10
REQUEST_INTERVAL=1
COMPUTE_DURATION=10

$ kubectl logs deployment/python-load-generator -n hc1kdw --tail=30 | head -14
2026-12-11 15:43:52,537 INFO ok hostname=python-backend-57cccf4846-xlp5m execution_time=10.02 result=28840
2026-12-11 15:43:52,586 INFO ok hostname=python-backend-57cccf4846-c2rj8 execution_time=10.0 result=33523
2026-12-11 15:43:52,588 INFO ok hostname=python-backend-57cccf4846-xjfjh execution_time=10.0 result=37744
2026-12-11 15:43:52,605 INFO ok hostname=python-backend-57cccf4846-bcx7z execution_time=10.01 result=31734
2026-12-11 15:43:52,605 INFO ok hostname=python-backend-57cccf4846-bcx7z execution_time=10.02 result=33281
2026-12-11 15:43:52,643 INFO ok hostname=python-backend-57cccf4846-7ftkc execution_time=10.0 result=58095
2026-12-11 15:43:52,650 INFO ok hostname=python-backend-57cccf4846-c2rj8 execution_time=10.05 result=35235
2026-12-11 15:43:53,221 INFO ok hostname=python-backend-57cccf4846-xlp5m execution_time=10.0 result=30209
2026-12-11 15:43:54,222 INFO batch 2: sending 10 requests
2026-12-11 15:44:04,251 INFO ok hostname=python-backend-57cccf4846-7ftkc execution_time=10.0 result=35081
2026-12-11 15:44:04,258 INFO ok hostname=python-backend-57cccf4846-c2rj8 execution_time=10.01 result=21649
2026-12-11 15:44:04,270 INFO ok hostname=python-backend-57cccf4846-c2rj8 execution_time=10.0 result=21061
2026-12-11 15:44:04,281 INFO ok hostname=python-backend-57cccf4846-xjfjh execution_time=10.0 result=38286
2026-12-11 15:44:04,297 INFO ok hostname=python-backend-57cccf4846-xjfjh execution_time=10.0 result=34544
```

The new Pod runs with the new values, sends ten 10-second requests per batch, and the requests are distributed over all backend Pods by the Service.

## 6. Resource management

| Component | CPU request | CPU limit | Memory request | Memory limit |
| --- | --- | --- | --- | --- |
| Python backend | 100m | 500m | 128Mi | 256Mi |
| Nginx frontend | 50m | 250m | 64Mi | 128Mi |
| Load generator | 50m | 200m | 64Mi | 128Mi |

Low load (`kubectl top pods -n hc1kdw` at 15:32:18):

```
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-pdqw6          30m          27Mi            
python-backend-57cccf4846-xjfjh          2m           27Mi            
python-load-generator-6fff9c4dbd-n4rnp   0m           27Mi            
```

High load (`kubectl top pods -n hc1kdw` at 15:46:17):

```
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-7ftkc          435m         27Mi            
python-backend-57cccf4846-bcx7z          445m         27Mi            
python-backend-57cccf4846-c2rj8          432m         27Mi            
python-backend-57cccf4846-xjfjh          461m         27Mi            
python-backend-57cccf4846-xlp5m          461m         27Mi            
python-load-generator-6cfb788c8b-68bjm   3m           28Mi            
```

```
$ kubectl top nodes
NAME     CPU(cores)   CPU%   MEMORY(bytes)   MEMORY%   
master   832m         20%    2070Mi          26%       
node-1   3577m        44%    2856Mi          17%       
node-2   1031m        25%    2252Mi          28%       
node-3   2980m        37%    2777Mi          17%       
node-4   1960m        49%    1983Mi          25%       
```

The cluster is shared, so the node figures also contain the workloads of other namespaces. The backend Pods stay just below their 500m limit even though ten calculations run in parallel, which shows the CPU throttling. No Pod was restarted during the experiments.

**What is the difference between CPU requests and CPU limits?** The request is the amount of CPU reserved for the container. The scheduler only places the Pod on a node that still has this much unreserved CPU, and under contention the container gets CPU time in proportion to its request. The limit is the upper bound the container can never exceed, even if the node has idle CPU.

**What happens when a container tries to consume more CPU than its limit?** It is throttled. The kernel stops the container for the rest of each scheduling period after its quota is used up. The container keeps running, it only becomes slower.

**What happens when a container exceeds its memory limit?** Memory cannot be throttled, so the kernel kills the container (`OOMKilled`, exit code 137) and the kubelet restarts it according to the restart policy of the Pod.

**Why are CPU requests important for HPA?** The HPA measures utilization as a percentage of the request: used CPU divided by requested CPU. Without a CPU request there is no base value and the HPA cannot calculate the utilization. With a 100m request, the 50% target means an average usage of 50m per Pod.

**Which component should consume most of the CPU during the high-load experiment?** The Python backend, because it performs the prime number calculation. The load generator only sends HTTP requests and waits for the answers, and Nginx is not on the path of the generated load. The measurement above confirms this: about 2.2 CPU cores for the five backend Pods, 3m for the load generator and 0m for Nginx.

## 7. HPA

The HPA is defined in `k8s/python-hpa.yaml` (and in `helm/webapp/templates/python-hpa.yaml`). It targets the `python-backend` Deployment, keeps the replica count between 2 and 5, and uses the average CPU utilization with a target of 50%.

**Relationship between CPU requests, CPU utilization and HPA scaling.** CPU utilization of a Pod is its measured CPU usage divided by its CPU request. The HPA takes the average over all backend Pods and calculates `desiredReplicas = ceil(currentReplicas * currentUtilization / targetUtilization)`. The backend requests 100m, so the 50% target is reached at 50m per Pod. A backend Pod can use up to its 500m limit, which is 500% utilization, so under load the HPA quickly scales to the maximum of five replicas. When the load stops, the utilization drops, and after the scale-down stabilization window (5 minutes by default) the HPA returns to two replicas.

### Experiment A: minimum replica count (low load)

```
$ kubectl get configmap load-generator-config -n hc1kdw -o jsonpath='{.data}'; echo
{"BACKEND_URL":"http://python-backend:8230","COMPUTE_DURATION":"1","CONCURRENT_REQUESTS":"1","REQUEST_INTERVAL":"30"}

$ while true; do date +%T; kubectl get hpa -n hc1kdw; kubectl top pods -n hc1kdw; sleep 20; done
...
15:31:37
NAME         REFERENCE                   TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 1%/50%   2         5         2          7m13s
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-pdqw6          1m           27Mi            
python-backend-57cccf4846-xjfjh          2m           27Mi            
python-load-generator-6fff9c4dbd-n4rnp   0m           27Mi            

15:31:57
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 16%/50%   2         5         2          7m34s
...
15:32:59
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 17%/50%   2         5         2          8m35s
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-pdqw6          1m           27Mi            
python-backend-57cccf4846-xjfjh          1m           27Mi            
python-load-generator-6fff9c4dbd-n4rnp   0m           27Mi            

$ kubectl get deployment python-backend -n hc1kdw
NAME             READY   UP-TO-DATE   AVAILABLE   AGE
python-backend   2/2     2            2           8m55s
```

The utilization stays between 1% and 17% and the backend keeps running with two replicas.

### Experiment B: scale up

The load generator was switched from the low to the medium configuration (10 / 2 / 2) a few seconds before the first sample below.

```
$ while true; do date +%T; kubectl get hpa -n hc1kdw; kubectl top pods -n hc1kdw; sleep 20; done
15:34:41
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 18%/50%   2         5         2          10m
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-c2rj8          1m           27Mi            
python-backend-57cccf4846-xjfjh          35m          27Mi            
python-load-generator-6fff9c4dbd-n4rnp   0m           27Mi            

15:35:02
NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 102%/50%   2         5         2          10m
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-c2rj8          89m          27Mi            
python-backend-57cccf4846-xjfjh          115m         27Mi            
python-load-generator-6cf86c4c7d-5kf42   2m           27Mi            
python-load-generator-6fff9c4dbd-n4rnp   1m           27Mi            

15:35:22
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 83%/50%   2         5         4          10m
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-bcx7z          64m          27Mi            
python-backend-57cccf4846-c2rj8          75m          27Mi            
python-backend-57cccf4846-xjfjh          91m          27Mi            
python-backend-57cccf4846-xlp5m          48m          26Mi            
python-load-generator-6cf86c4c7d-5kf42   1m           27Mi            

15:35:42
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 37%/50%   2         5         5          11m
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-7ftkc          45m          26Mi            
python-backend-57cccf4846-bcx7z          119m         27Mi            
python-backend-57cccf4846-c2rj8          73m          27Mi            
python-backend-57cccf4846-xjfjh          2m           27Mi            
python-backend-57cccf4846-xlp5m          42m          26Mi            
python-load-generator-6cf86c4c7d-5kf42   1m           27Mi            
...
```

The HPA increased the replica count from two to four and then to five within one minute. With five replicas the utilization dropped below the target (12% to 44% during the following seven minutes).

Then the high-load configuration (1 / 10 / 10) was applied. The utilization stays around 400%, the HPA would like to have more replicas, but it does not exceed the maximum of five:

```
$ while true; do date +%T; kubectl get hpa -n hc1kdw; kubectl top pods -n hc1kdw; sleep 20; done
15:44:15
NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 384%/50%   2         5         5          19m
...
15:45:16
NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 414%/50%   2         5         5          20m
...
15:46:37
NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 441%/50%   2         5         5          22m
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-575b85f9c9-t6dr5          0m           7Mi             
python-backend-57cccf4846-7ftkc          435m         27Mi            
python-backend-57cccf4846-bcx7z          445m         27Mi            
python-backend-57cccf4846-c2rj8          471m         27Mi            
python-backend-57cccf4846-xjfjh          408m         27Mi            
python-backend-57cccf4846-xlp5m          448m         27Mi            
python-load-generator-6cfb788c8b-68bjm   3m           28Mi            

$ kubectl describe hpa python-hpa -n hc1kdw
Name:                                                  python-hpa
Namespace:                                             hc1kdw
Labels:                                                <none>
Annotations:                                           <none>
CreationTimestamp:                                     Fri, 11 Dec 2026 15:24:24 +0000
Reference:                                             Deployment/python-backend
Metrics:                                               ( current / target )
  resource cpu on pods  (as a percentage of request):  408% (408m) / 50%
Min replicas:                                          2
Max replicas:                                          5
Deployment pods:                                       5 current / 5 desired
Conditions:
  Type            Status  Reason               Message
  ----            ------  ------               -------
  AbleToScale     True    ScaleDownStabilized  recent recommendations were higher than current one, applying the highest recent recommendation
  ScalingActive   True    ValidMetricFound     the HPA was able to successfully calculate a replica count from cpu resource utilization (percentage of request)
  ScalingLimited  True    TooManyReplicas      the desired replica count is more than the maximum replica count
Events:
  Type     Reason                        Age                From                       Message
  ----     ------                        ----               ----                       -------
  Warning  FailedGetResourceMetric       22m (x2 over 22m)  horizontal-pod-autoscaler  failed to get cpu utilization: unable to get metrics for resource cpu: no metrics returned from resource metrics API
  Warning  FailedComputeMetricsReplicas  22m (x2 over 22m)  horizontal-pod-autoscaler  invalid metrics (1 invalid out of 1), first error is: failed to get cpu resource metric value: failed to get cpu utilization: unable to get metrics for resource cpu: no metrics returned from resource metrics API
  Warning  FailedGetResourceMetric       21m                horizontal-pod-autoscaler  failed to get cpu utilization: did not receive metrics for targeted pods (pods might be unready)
  Warning  FailedComputeMetricsReplicas  21m                horizontal-pod-autoscaler  invalid metrics (1 invalid out of 1), first error is: failed to get cpu resource metric value: failed to get cpu utilization: did not receive metrics for targeted pods (pods might be unready)
  Normal   SuccessfulRescale             21m                horizontal-pod-autoscaler  New size: 5; reason: cpu resource utilization (percentage of request) above target
  Normal   SuccessfulRescale             16m                horizontal-pod-autoscaler  New size: 2; reason: All metrics below target
  Normal   SuccessfulRescale             12m (x2 over 21m)  horizontal-pod-autoscaler  New size: 4; reason: cpu resource utilization (percentage of request) above target
  Normal   SuccessfulRescale             11m                horizontal-pod-autoscaler  New size: 5; reason:
```

The warnings at the top belong to the first seconds after the deployment, when the metrics of the new Pods were not available yet. The first scale-up to five and the return to two in the event list were caused by the manual `/api/compute` calls of section 10.1.

### Experiment C: scale down

The load generator was switched back to the low configuration (30 / 1 / 1) shortly before the first sample below.

```
$ while true; do date +%T; kubectl get hpa -n hc1kdw --no-headers; sleep 20; done
15:47:16 python-hpa   Deployment/python-backend   cpu: 357%/50%   2     5     5     22m
15:47:36 python-hpa   Deployment/python-backend   cpu: 445%/50%   2     5     5     23m
15:47:56 python-hpa   Deployment/python-backend   cpu: 396%/50%   2     5     5     23m
15:48:17 python-hpa   Deployment/python-backend   cpu: 319%/50%   2     5     5     23m
15:48:37 python-hpa   Deployment/python-backend   cpu: 3%/50%   2     5     5     24m
15:48:57 python-hpa   Deployment/python-backend   cpu: 5%/50%   2     5     5     24m
...
15:52:40 python-hpa   Deployment/python-backend   cpu: 1%/50%   2     5     5     28m
15:53:01 python-hpa   Deployment/python-backend   cpu: 8%/50%   2     5     5     28m
15:53:21 python-hpa   Deployment/python-backend   cpu: 15%/50%   2     5     2     28m

$ kubectl get hpa -n hc1kdw
NAME         REFERENCE                   TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 1%/50%   2         5         2          29m

$ kubectl get pods -n hc1kdw
NAME                                   READY   STATUS    RESTARTS   AGE
nginx-frontend-575b85f9c9-t6dr5        1/1     Running   0          25m
python-backend-57cccf4846-bcx7z        1/1     Running   0          18m
python-backend-57cccf4846-xjfjh        1/1     Running   0          28m
python-load-generator-cf76d556-hw8xs   1/1     Running   0          6m30s

$ kubectl describe hpa python-hpa -n hc1kdw | sed -n '/^Events/,$p' | grep -E 'Reason|SuccessfulRescale'
  Type     Reason                        Age                From                       Message
  Normal   SuccessfulRescale             28m                horizontal-pod-autoscaler  New size: 5; reason: cpu resource utilization (percentage of request) above target
  Normal   SuccessfulRescale             18m (x2 over 28m)  horizontal-pod-autoscaler  New size: 4; reason: cpu resource utilization (percentage of request) above target
  Normal   SuccessfulRescale             18m                horizontal-pod-autoscaler  New size: 5; reason:
  Normal   SuccessfulRescale             39s (x2 over 22m)  horizontal-pod-autoscaler  New size: 2; reason: All metrics below target
```

The utilization dropped at 15:48:37, but the HPA kept five replicas for the 5-minute stabilization window and then returned to two replicas in one step at 15:53:21.

## 8. Fault tolerance

The answers to the questions of section 7.3 of the assignment are in [README.txt](README.txt).

### Python backend recovery

One of the two backend Pods was deleted while `/api/info` was called through Nginx every second.

```
$ kubectl get pods -n hc1kdw -l app=python-backend -o wide
NAME                              READY   STATUS    RESTARTS   AGE    IP             NODE     NOMINATED NODE   READINESS GATES
python-backend-57cccf4846-pdqw6   1/1     Running   0          9m6s   10.244.2.161   node-2   <none>           <none>
python-backend-57cccf4846-xjfjh   1/1     Running   0          8m5s   10.244.1.215   node-1   <none>           <none>

$ kubectl get endpoints python-backend -n hc1kdw
NAME             ENDPOINTS                             AGE
python-backend   10.244.1.215:5000,10.244.2.161:5000   9m6s

$ kubectl delete pod python-backend-57cccf4846-pdqw6 -n hc1kdw --wait=false
pod "python-backend-57cccf4846-pdqw6" deleted

$ while true; do curl -s -m 3 http://10.254.0.88:30973/api/info; sleep 1; done
15:33:33 {"hostname":"python-backend-57cccf4846-pdqw6","version":"1.0"} HTTP 200
15:33:34 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:35 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:36 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:37 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:38 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:39 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:40 {"hostname":"python-backend-57cccf4846-c2rj8","version":"1.0"} HTTP 200
15:33:41 {"hostname":"python-backend-57cccf4846-c2rj8","version":"1.0"} HTTP 200
15:33:42 {"hostname":"python-backend-57cccf4846-c2rj8","version":"1.0"} HTTP 200
15:33:43 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:44 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:45 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:46 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:47 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200
15:33:48 {"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"} HTTP 200

$ kubectl exec deployment/python-load-generator -n hc1kdw -- python -c "import requests; [print(requests.get('http://python-backend:8230/api/info', timeout=5).text.strip()) for _ in range(6)]"
{"hostname":"python-backend-57cccf4846-c2rj8","version":"1.0"}
{"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"}
{"hostname":"python-backend-57cccf4846-c2rj8","version":"1.0"}
{"hostname":"python-backend-57cccf4846-c2rj8","version":"1.0"}
{"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"}
{"hostname":"python-backend-57cccf4846-xjfjh","version":"1.0"}

$ kubectl get pods -n hc1kdw -l app=python-backend -w
NAME                              READY   STATUS    RESTARTS   AGE
python-backend-57cccf4846-pdqw6   1/1     Running   0          9m7s
python-backend-57cccf4846-xjfjh   1/1     Running   0          8m6s
python-backend-57cccf4846-pdqw6   1/1     Terminating   0          9m9s
python-backend-57cccf4846-c2rj8   0/1     Pending       0          0s
python-backend-57cccf4846-c2rj8   0/1     Pending       0          0s
python-backend-57cccf4846-c2rj8   0/1     ContainerCreating   0          0s
python-backend-57cccf4846-c2rj8   0/1     Running             0          3s
python-backend-57cccf4846-c2rj8   1/1     Running             0          5s
python-backend-57cccf4846-pdqw6   0/1     Terminating         0          9m40s
python-backend-57cccf4846-pdqw6   0/1     Terminating         0          9m40s
python-backend-57cccf4846-pdqw6   0/1     Terminating         0          9m40s

$ kubectl get endpoints python-backend -n hc1kdw
NAME             ENDPOINTS                            AGE
python-backend   10.244.1.215:5000,10.244.3.70:5000   9m52s

$ kubectl get hpa -n hc1kdw
NAME         REFERENCE                   TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 2%/50%   2         5         2          9m52s

$ kubectl get replicaset -n hc1kdw -l app=python-backend
NAME                        DESIRED   CURRENT   READY   AGE
python-backend-57cccf4846   2         2         2       9m52s
```

The ReplicaSet created the replacement Pod `c2rj8` in the same second, and it was ready 5 seconds later. Every request through Nginx and through the Python Service succeeded, the Service endpoints were updated to the new Pod IP, and the HPA replica count stayed at two.

### Nginx frontend recovery

```
$ kubectl get pods -n hc1kdw -l app=nginx-frontend -o wide
NAME                              READY   STATUS    RESTARTS   AGE   IP             NODE     NOMINATED NODE   READINESS GATES
nginx-frontend-575b85f9c9-7czrq   1/1     Running   0          23s   10.244.1.216   node-1   <none>           <none>

$ kubectl delete pod nginx-frontend-575b85f9c9-7czrq -n hc1kdw --wait=false
pod "nginx-frontend-575b85f9c9-7czrq" deleted

$ while true; do curl -s -o /dev/null -m 2 -w '%{http_code}' http://10.254.0.88:30973/; sleep 1; done
15:27:50 HTTP 200
15:27:51 HTTP 000
15:27:52 HTTP 000
15:27:53 HTTP 000
15:27:54 HTTP 200
15:27:55 HTTP 200
15:27:56 HTTP 200
15:27:57 HTTP 200
15:27:58 HTTP 200
15:27:59 HTTP 200
15:28:00 HTTP 200
15:28:01 HTTP 200
15:28:02 HTTP 200
15:28:03 HTTP 200

$ kubectl get pods -n hc1kdw -l app=nginx-frontend -w
NAME                              READY   STATUS    RESTARTS   AGE
nginx-frontend-575b85f9c9-7czrq   1/1     Running   0          23s
nginx-frontend-575b85f9c9-7czrq   1/1     Terminating   0          25s
nginx-frontend-575b85f9c9-t6dr5   0/1     Pending       0          0s
nginx-frontend-575b85f9c9-t6dr5   0/1     Pending       0          1s
nginx-frontend-575b85f9c9-t6dr5   0/1     ContainerCreating   0          1s
nginx-frontend-575b85f9c9-7czrq   0/1     Terminating         0          27s
nginx-frontend-575b85f9c9-7czrq   0/1     Terminating         0          27s
nginx-frontend-575b85f9c9-7czrq   0/1     Terminating         0          27s
nginx-frontend-575b85f9c9-t6dr5   1/1     Running             0          3s

$ kubectl get pods -n hc1kdw -l app=nginx-frontend -o wide
NAME                              READY   STATUS    RESTARTS   AGE   IP             NODE     NOMINATED NODE   READINESS GATES
nginx-frontend-575b85f9c9-t6dr5   1/1     Running   0          28s   10.244.1.217   node-1   <none>           <none>

$ curl -s http://10.254.0.88:30973/api/info
{"hostname":"python-backend-57cccf4846-qfzp7","version":"1.0"}
```

The frontend has a single replica, so it was unreachable for 3 seconds (`HTTP 000` means that no connection could be made), until the replacement Pod was running. After that it was accessible again without any manual action.

## 9. Helm

The chart is in `helm/webapp` and its name is `HC1KDWHW`. All settings are in `values.yaml`, see [helm/webapp/README.md](helm/webapp/README.md).

Install or upgrade with a single command:

```bash
./deploy.sh
```

The script checks that Helm is installed, installs the `webapp` release into the `hc1kdw` namespace if it does not exist (the namespace is created with `--create-namespace`), upgrades it if it already exists, and prints the status of the release. The namespace is the Neptun code, because every resource has to be deployed there.

To change the configuration, edit `helm/webapp/values.yaml` and run `./deploy.sh` again. To remove the application, run `helm uninstall webapp -n hc1kdw`.

Before the Helm experiments the resources created from the plain manifests were removed with `kubectl delete namespace hc1kdw`.

### A. Validate the chart

```
$ helm version --short
v3.22.2+g408a021

$ helm lint ./helm/webapp
==> Linting ./helm/webapp
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed
```

### B. Render the Kubernetes resources

The command renders all eight resources (two ConfigMaps, two Services, three Deployments and the HPA). Only the beginning of the output is shown here.

```
$ helm template webapp ./helm/webapp --namespace hc1kdw
---
# Source: HC1KDWHW/templates/load-generator-configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: load-generator-config
  namespace: hc1kdw
data:
  BACKEND_URL: "http://python-backend:8230"
  REQUEST_INTERVAL: "1"
  COMPUTE_DURATION: "5"
  CONCURRENT_REQUESTS: "3"
---
# Source: HC1KDWHW/templates/nginx-configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: nginx-config
  namespace: hc1kdw
...
```

### C. Install the application

```
$ kubectl get namespace hc1kdw
Error from server (NotFound): namespaces "hc1kdw" not found

$ ./deploy.sh
Release webapp not found in namespace hc1kdw, installing
NAME: webapp
LAST DEPLOYED: Fri Dec 11 15:57:22 2026
NAMESPACE: hc1kdw
STATUS: deployed
REVISION: 1
TEST SUITE: None

$ kubectl get all -n hc1kdw
NAME                                         READY   STATUS    RESTARTS   AGE
pod/nginx-frontend-cc9847c6f-svqxr           1/1     Running   0          7s
pod/python-backend-57cccf4846-s7cc6          1/1     Running   0          7s
pod/python-backend-57cccf4846-z7zvk          1/1     Running   0          7s
pod/python-load-generator-7d69b98dd4-xs75c   1/1     Running   0          7s

NAME                     TYPE        CLUSTER-IP       EXTERNAL-IP   PORT(S)        AGE
service/nginx-frontend   NodePort    10.98.115.95     <none>        80:30973/TCP   8s
service/python-backend   ClusterIP   10.111.160.111   <none>        8230/TCP       8s

NAME                                    READY   UP-TO-DATE   AVAILABLE   AGE
deployment.apps/nginx-frontend          1/1     1            1           8s
deployment.apps/python-backend          2/2     2            2           8s
deployment.apps/python-load-generator   1/1     1            1           8s

NAME                                               DESIRED   CURRENT   READY   AGE
replicaset.apps/nginx-frontend-cc9847c6f           1         1         1       8s
replicaset.apps/python-backend-57cccf4846          2         2         2       8s
replicaset.apps/python-load-generator-7d69b98dd4   1         1         1       8s

NAME                                             REFERENCE                   TARGETS              MINPODS   MAXPODS   REPLICAS   AGE
horizontalpodautoscaler.autoscaling/python-hpa   Deployment/python-backend   cpu: <unknown>/50%   2         5         0          8s

$ kubectl get configmap -n hc1kdw
NAME                    DATA   AGE
kube-root-ca.crt        1      9s
load-generator-config   4      9s
nginx-config            2      9s

$ kubectl get namespace hc1kdw
NAME     STATUS   AGE
hc1kdw   Active   9s

$ curl -s http://10.254.0.88:30973/ | grep -E '<title>|<h1>'
  <title>Kubernetes homework</title>
  <h1>Kubernetes homework</h1>

$ curl -s http://10.254.0.88:30973/api/message
{"application":"Kubernetes homework","message":"Hello from Python!"}

$ for i in 1 2 3 4; do curl -s http://10.254.0.88:30973/api/info; done
{"hostname":"python-backend-57cccf4846-s7cc6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-s7cc6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-s7cc6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-z7zvk","version":"1.0"}
```

The chart installs the load generator with the initial values (1 / 5 / 3). This load scales the backend from two to five replicas in about 90 seconds:

```
$ while true; do date +%T; kubectl get hpa -n hc1kdw --no-headers; sleep 20; done
15:57:32 python-hpa   Deployment/python-backend   cpu: <unknown>/50%   2     5     0     9s
15:57:52 python-hpa   Deployment/python-backend   cpu: <unknown>/50%   2     5     2     30s
15:58:13 python-hpa   Deployment/python-backend   cpu: 398%/50%   2     5     2     50s
15:58:33 python-hpa   Deployment/python-backend   cpu: 425%/50%   2     5     4     70s
15:58:53 python-hpa   Deployment/python-backend   cpu: 270%/50%   2     5     5     90s
15:59:13 python-hpa   Deployment/python-backend   cpu: 263%/50%   2     5     5     110s
15:59:33 python-hpa   Deployment/python-backend   cpu: 139%/50%   2     5     5     2m10s
15:59:53 python-hpa   Deployment/python-backend   cpu: 225%/50%   2     5     5     2m30s

$ kubectl top pods -n hc1kdw
NAME                                     CPU(cores)   MEMORY(bytes)   
nginx-frontend-cc9847c6f-svqxr           0m           7Mi             
python-backend-57cccf4846-nrhjh          361m         27Mi            
python-backend-57cccf4846-r6cpc          102m         27Mi            
python-backend-57cccf4846-s7cc6          310m         27Mi            
python-backend-57cccf4846-xzxq9          281m         27Mi            
python-backend-57cccf4846-z7zvk          219m         27Mi            
python-load-generator-7d69b98dd4-xs75c   2m           27Mi            
```

### D. Inspect the release

```
$ helm list -n hc1kdw
NAME  	NAMESPACE	REVISION	UPDATED                                	STATUS  	CHART         	APP VERSION
webapp	hc1kdw   	1       	2026-12-11 15:57:22.929192006 +0000 UTC	deployed	HC1KDWHW-0.1.0	1.0        

$ helm status webapp -n hc1kdw
NAME: webapp
LAST DEPLOYED: Fri Dec 11 15:57:22 2026
NAMESPACE: hc1kdw
STATUS: deployed
REVISION: 1
TEST SUITE: None

$ helm get values webapp -n hc1kdw
USER-SUPPLIED VALUES:
null
```

`helm get values` prints `null` because nothing was overridden on the command line. The settings come from the `values.yaml` of the chart, and `helm get values webapp -n hc1kdw --all` lists them.

### E. Change configuration and upgrade

The load-generator request interval was changed from 1 to 10 seconds in `values.yaml`.

```
$ kubectl exec deployment/python-load-generator -n hc1kdw -- env | grep REQUEST_INTERVAL
REQUEST_INTERVAL=1

$ sed -i 's/requestInterval: 1$/requestInterval: 10/' helm/webapp/values.yaml

$ grep -A4 '  config:' helm/webapp/values.yaml
  config:
    requestInterval: 10
    computeDuration: 5
    concurrentRequests: 3

$ ./deploy.sh
Release webapp already exists in namespace hc1kdw, upgrading
NAME: webapp
LAST DEPLOYED: Fri Dec 11 16:00:32 2026
NAMESPACE: hc1kdw
STATUS: deployed
REVISION: 2
TEST SUITE: None

$ helm history webapp -n hc1kdw
REVISION	UPDATED                 	STATUS    	CHART         	APP VERSION	DESCRIPTION     
1       	Fri Dec 11 15:57:22 2026	superseded	HC1KDWHW-0.1.0	1.0        	Install complete
2       	Fri Dec 11 16:00:32 2026	deployed  	HC1KDWHW-0.1.0	1.0        	Upgrade complete

$ kubectl get configmap load-generator-config -n hc1kdw -o jsonpath='{.data}'; echo
{"BACKEND_URL":"http://python-backend:8230","COMPUTE_DURATION":"5","CONCURRENT_REQUESTS":"3","REQUEST_INTERVAL":"10"}

$ kubectl get pods -n hc1kdw -l app=python-load-generator
NAME                                     READY   STATUS        RESTARTS   AGE
python-load-generator-574c87f67-2h7np    1/1     Running       0          17s
python-load-generator-7d69b98dd4-xs75c   1/1     Terminating   0          3m26s

$ kubectl exec deployment/python-load-generator -n hc1kdw -- env | grep REQUEST_INTERVAL
REQUEST_INTERVAL=10

$ kubectl logs deployment/python-load-generator -n hc1kdw | head -6
2026-12-11 16:00:40,847 INFO load generator started url=http://python-backend:8230/api/compute interval=10.0 duration=5.0 concurrency=3
2026-12-11 16:00:40,848 INFO batch 1: sending 3 requests
2026-12-11 16:00:45,949 INFO ok hostname=python-backend-57cccf4846-z7zvk execution_time=5.03 result=18893
2026-12-11 16:00:46,023 INFO ok hostname=python-backend-57cccf4846-xzxq9 execution_time=5.0 result=23333
2026-12-11 16:00:46,043 INFO ok hostname=python-backend-57cccf4846-z7zvk execution_time=5.1 result=18394
2026-12-11 16:00:56,053 INFO batch 2: sending 3 requests

$ while true; do date +%T; kubectl get hpa -n hc1kdw --no-headers; sleep 20; done
16:01:35 python-hpa   Deployment/python-backend   cpu: 73%/50%   2     5     5     4m12s
16:01:55 python-hpa   Deployment/python-backend   cpu: 44%/50%   2     5     5     4m32s
16:02:15 python-hpa   Deployment/python-backend   cpu: 84%/50%   2     5     5     4m52s
16:02:35 python-hpa   Deployment/python-backend   cpu: 26%/50%   2     5     5     5m13s
```

Helm created revision 2 and updated the ConfigMap. The Pod template of the load generator contains a checksum of its ConfigMap, so the upgrade also replaced the load-generator Pod, and the new Pod runs with the 10-second interval. The utilization on five replicas dropped from the 139% to 270% measured after the installation to between 26% and 84%.

One side effect was observed: `helm upgrade` writes `python.replicas` (2) back into the Deployment, so the backend was scaled from five to two replicas for a moment, and the HPA scaled it up again within 30 seconds.

```
$ kubectl describe deployment python-backend -n hc1kdw | sed -n '/^Events/,$p'
Events:
  Type    Reason             Age                  From                   Message
  ----    ------             ----                 ----                   -------
  Normal  ScalingReplicaSet  4m12s                deployment-controller  Scaled up replica set python-backend-57cccf4846 to 2
  Normal  ScalingReplicaSet  62s                  deployment-controller  Scaled down replica set python-backend-57cccf4846 to 2 from 5
  Normal  ScalingReplicaSet  51s (x2 over 3m26s)  deployment-controller  Scaled up replica set python-backend-57cccf4846 to 4 from 2
  Normal  ScalingReplicaSet  35s (x2 over 3m11s)  deployment-controller  Scaled up replica set python-backend-57cccf4846 to 5 from 4
```

### F. Uninstall the application

```
$ kubectl get secret -n hc1kdw
NAME                           TYPE                 DATA   AGE
sh.helm.release.v1.webapp.v1   helm.sh/release.v1   1      5m49s
sh.helm.release.v1.webapp.v2   helm.sh/release.v1   1      2m40s

$ helm uninstall webapp -n hc1kdw
release "webapp" uninstalled

$ helm list -n hc1kdw
NAME	NAMESPACE	REVISION	UPDATED	STATUS	CHART	APP VERSION

$ kubectl get all -n hc1kdw
No resources found in hc1kdw namespace.

$ kubectl get configmap,hpa,secret -n hc1kdw
NAME                         DATA   AGE
configmap/kube-root-ca.crt   1      6m31s

$ kubectl get namespace hc1kdw
NAME     STATUS   AGE
hc1kdw   Active   6m31s

$ curl -s -o /dev/null -m 3 -w 'HTTP %{http_code}\n' http://10.254.0.88:30973/
HTTP 000
```

**What is removed by `helm uninstall`?** Every resource of the release is deleted: the three Deployments (and with them their ReplicaSets and Pods), the two Services, the two ConfigMaps, the HPA, and the release history that Helm stores in Secrets in the namespace. The namespace itself is not removed, because it was created by `--create-namespace` and is not a resource of the chart. It stays empty (only the `kube-root-ca.crt` ConfigMap, which Kubernetes creates in every namespace, remains) and can be deleted with `kubectl delete namespace hc1kdw`.

The application can be installed again with the same script (with the original `values.yaml`):

```
$ ./deploy.sh
Release webapp not found in namespace hc1kdw, installing
NAME: webapp
LAST DEPLOYED: Fri Dec 11 16:04:00 2026
NAMESPACE: hc1kdw
STATUS: deployed
REVISION: 1
TEST SUITE: None

$ helm list -n hc1kdw
NAME  	NAMESPACE	REVISION	UPDATED                                	STATUS  	CHART         	APP VERSION
webapp	hc1kdw   	1       	2026-12-11 16:04:00.723817451 +0000 UTC	deployed	HC1KDWHW-0.1.0	1.0        

$ curl -s -o /dev/null -m 3 -w 'HTTP %{http_code}\n' http://10.254.0.88:30973/
HTTP 200

$ curl -s http://10.254.0.88:30973/api/message
{"application":"Kubernetes homework","message":"Hello from Python!"}
```

## 10. Test results

| No. | Test | Result | Output |
| --- | --- | --- | --- |
| 1 | Access the frontend | Nginx returns the HTML page | 10.1 |
| 2 | Call `/api/message` | Python returns JSON | 10.1 |
| 3 | Call `/api/info` repeatedly | Two different backend hostnames | 10.1 |
| 4 | Call `/api/compute` | 10-second calculation, 15-second maximum | 10.1 |
| 5 | Inspect backend replicas | Two Python Pods are running | 10.1 |
| 6 | Inspect resource consumption | CPU and memory metrics are available | Section 6 |
| 7 | Increase load-generator workload | Utilization rises from 1%-17% to 102% and then to about 400% | Sections 5 and 7 |
| 8 | Observe HPA | Replicas increase from two to five and do not exceed five | Section 7, experiment B |
| 9 | Reduce generated load | Replicas return to two after 5 minutes | Section 7, experiment C |
| 10 | Delete a Python Pod | Replacement ready in 5 seconds, no failed request | Section 8 |
| 11 | Delete the Nginx Pod | Replacement running in 3 seconds | Section 8 |
| 12 | Change a ConfigMap | New HTML page is served, new load-generator values are used | 10.2 and section 5 |
| 13 | Upgrade a Python image | Rolling update to 2.0, no failed request | 10.3 |
| 14 | Deploy using Helm | All resources are installed | Section 9, C |
| 15 | Upgrade using Helm | Revision 2, new configuration in the running Pod | Section 9, E |
| 16 | Uninstall using Helm | The release and its resources are removed | Section 9, F |

Screenshots of the most important results are in section 10.4.

### 10.1 Frontend and backend API

```
$ curl -s -i http://10.254.0.88:30973/
HTTP/1.1 200 OK
Server: nginx/1.27.5
Date: Fri, 11 Dec 2026 15:24:56 GMT
Content-Type: text/html
Content-Length: 818
Last-Modified: Fri, 11 Dec 2026 15:24:25 GMT
Connection: keep-alive
ETag: "6b1c15a9-332"
Accept-Ranges: bytes

<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Kubernetes homework</title>
</head>
<body>
  <h1>Kubernetes homework</h1>
  <p>
    <button onclick="call('/api/message')">Get backend message</button>
    <button onclick="call('/api/info')">Get backend info</button>
    <button onclick="call('/api/compute?seconds=5')">Run CPU-intensive calculation</button>
  </p>
...

$ curl -s http://10.254.0.88:30973/api/message
{"application":"Kubernetes homework","message":"Hello from Python!"}

$ for i in 1 2 3 4 5 6 7 8; do curl -s http://10.254.0.88:30973/api/info; done
{"hostname":"python-backend-57cccf4846-mz6vf","version":"1.0"}
{"hostname":"python-backend-57cccf4846-pdqw6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-pdqw6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-pdqw6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-mz6vf","version":"1.0"}
{"hostname":"python-backend-57cccf4846-mz6vf","version":"1.0"}
{"hostname":"python-backend-57cccf4846-pdqw6","version":"1.0"}
{"hostname":"python-backend-57cccf4846-pdqw6","version":"1.0"}

$ curl -s 'http://10.254.0.88:30973/api/compute?seconds=10'
{"calculation":"prime numbers","execution_time":10.0,"hostname":"python-backend-57cccf4846-mz6vf","result":68351}

$ curl -s 'http://10.254.0.88:30973/api/compute?seconds=60'
{"calculation":"prime numbers","execution_time":15.01,"hostname":"python-backend-57cccf4846-mz6vf","result":78196}

$ curl -s -i http://10.254.0.88:30973/health
HTTP/1.1 200 OK
Server: nginx/1.27.5
Date: Fri, 11 Dec 2026 15:25:21 GMT
Content-Type: application/json
Content-Length: 16
Connection: keep-alive

{"status":"ok"}

$ for n in 10.254.0.105 10.254.2.114 10.254.1.202; do curl -s -o /dev/null -w "$n -> HTTP %{http_code}\n" http://$n:30973/; done
10.254.0.105 -> HTTP 200
10.254.2.114 -> HTTP 200
10.254.1.202 -> HTTP 200

$ kubectl get pods -n hc1kdw -l app=python-backend -o wide
NAME                              READY   STATUS    RESTARTS   AGE   IP             NODE     NOMINATED NODE   READINESS GATES
python-backend-57cccf4846-mz6vf   1/1     Running   0          57s   10.244.3.60    node-3   <none>           <none>
python-backend-57cccf4846-pdqw6   1/1     Running   0          57s   10.244.2.161   node-2   <none>           <none>
```

The frontend is reachable on the NodePort of every node. The `seconds=60` request was limited to 15 seconds.

The two manual `/api/compute` calls kept one backend Pod at its CPU limit for 25 seconds (`kubectl top pods` showed 501m for it). The HPA measured 251% average utilization and scaled the backend to five replicas, then returned to two replicas after the stabilization window. These are the first `SuccessfulRescale` events in section 7.

### 10.2 Nginx configuration update

The heading of the HTML page was changed, the ConfigMap manifest was generated again from the `nginx` directory and applied. The ConfigMap is mounted with `subPath`, so the running Pod keeps the old files until the Deployment is restarted.

```
$ curl -s http://10.254.0.88:30973/ | grep '<h1>'
  <h1>Kubernetes homework</h1>

$ sed -i 's#<h1>Kubernetes homework</h1>#<h1>Kubernetes homework - updated page</h1>#' nginx/index.html

$ kubectl create configmap nginx-config -n hc1kdw --from-file=nginx.conf=nginx/nginx.conf --from-file=index.html=nginx/index.html --dry-run=client -o yaml > k8s/nginx-configmap.yaml

$ kubectl apply -f k8s/nginx-configmap.yaml
configmap/nginx-config configured

$ curl -s http://10.254.0.88:30973/ | grep '<h1>'
  <h1>Kubernetes homework</h1>

$ kubectl rollout restart deployment/nginx-frontend -n hc1kdw
deployment.apps/nginx-frontend restarted

$ kubectl rollout status deployment/nginx-frontend -n hc1kdw --timeout=120s
Waiting for deployment spec update to be observed...
Waiting for deployment "nginx-frontend" rollout to finish: 0 out of 1 new replicas have been updated...
Waiting for deployment "nginx-frontend" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "nginx-frontend" rollout to finish: 1 old replicas are pending termination...
deployment "nginx-frontend" successfully rolled out

$ kubectl get pods -n hc1kdw -l app=nginx-frontend
NAME                              READY   STATUS        RESTARTS   AGE
nginx-frontend-575b85f9c9-7czrq   1/1     Running       0          4s
nginx-frontend-77bf8d9c99-zfdc7   1/1     Terminating   0          3m4s

$ curl -s http://10.254.0.88:30973/ | grep '<h1>'
  <h1>Kubernetes homework - updated page</h1>

$ curl -s http://10.254.0.88:30973/api/message
{"application":"Kubernetes homework","message":"Hello from Python!"}
```

The Nginx image was not rebuilt. The repository contains the original page.

### 10.3 Python application update

Version 2.0 of the image was built from a copy of `python-app` in which two lines of `app.py` were changed. The repository contains the source of version 1.0.

```diff
11c11
< VERSION = "1.0"
---
> VERSION = "2.0"
43c43
<     return jsonify(message="Hello from Python!", application="Kubernetes homework")
---
>     return jsonify(message="Hello from Python, version 2.0!", application="Kubernetes homework")
```

```bash
docker build -t emberaron/python-homework:2.0 python-app-v2
docker push emberaron/python-homework:2.0
```

The image tag was changed in both Deployment manifests, so the backend and the load generator keep using the same image. `/api/message` was called through Nginx every second during the rollout.

```
$ sed -i 's#emberaron/python-homework:1.0#emberaron/python-homework:2.0#' k8s/python-deployment.yaml k8s/load-generator-deployment.yaml

$ kubectl apply -f k8s/python-deployment.yaml -f k8s/load-generator-deployment.yaml
deployment.apps/python-backend configured
deployment.apps/python-load-generator configured

$ kubectl rollout status deployment/python-backend -n hc1kdw --timeout=180s
Waiting for deployment "python-backend" rollout to finish: 0 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "python-backend" rollout to finish: 1 old replicas are pending termination...
deployment "python-backend" successfully rolled out

$ kubectl get pods -n hc1kdw -l app=python-backend -w
NAME                              READY   STATUS    RESTARTS   AGE
python-backend-57cccf4846-bcx7z   1/1     Running   0          19m
python-backend-57cccf4846-xjfjh   1/1     Running   0          28m
python-backend-75ff86db7c-xgjdm   0/1     Pending   0          1s
python-backend-75ff86db7c-xgjdm   0/1     Pending   0          1s
python-backend-75ff86db7c-xgjdm   0/1     ContainerCreating   0          1s
python-backend-75ff86db7c-xgjdm   0/1     Running             0          8s
python-backend-75ff86db7c-xgjdm   1/1     Running             0          11s
python-backend-57cccf4846-bcx7z   1/1     Terminating         0          19m
python-backend-75ff86db7c-lkd97   0/1     Pending             0          1s
python-backend-75ff86db7c-lkd97   0/1     Pending             0          1s
python-backend-75ff86db7c-lkd97   0/1     ContainerCreating   0          1s
python-backend-75ff86db7c-lkd97   0/1     Running             0          6s
python-backend-75ff86db7c-lkd97   1/1     Running             0          11s
python-backend-57cccf4846-xjfjh   1/1     Terminating         0          29m

$ while true; do curl -s http://10.254.0.88:30973/api/message; sleep 1; done
...
15:54:11 {"application":"Kubernetes homework","message":"Hello from Python!"} HTTP 200
15:54:12 {"application":"Kubernetes homework","message":"Hello from Python!"} HTTP 200
15:54:13 {"application":"Kubernetes homework","message":"Hello from Python!"} HTTP 200
15:54:14 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
15:54:15 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
15:54:16 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
15:54:17 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
15:54:18 {"application":"Kubernetes homework","message":"Hello from Python!"} HTTP 200
15:54:19 {"application":"Kubernetes homework","message":"Hello from Python!"} HTTP 200
15:54:20 {"application":"Kubernetes homework","message":"Hello from Python!"} HTTP 200
15:54:21 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
15:54:22 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
15:54:23 {"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"} HTTP 200
...

$ kubectl get replicaset -n hc1kdw -l app=python-backend -o wide
NAME                        DESIRED   CURRENT   READY   AGE   CONTAINERS       IMAGES                          SELECTOR
python-backend-57cccf4846   0         0         0       30m   python-backend   emberaron/python-homework:1.0   app=python-backend,pod-template-hash=57cccf4846
python-backend-75ff86db7c   2         2         2       38s   python-backend   emberaron/python-homework:2.0   app=python-backend,pod-template-hash=75ff86db7c

$ kubectl rollout history deployment/python-backend -n hc1kdw
deployment.apps/python-backend 
REVISION  CHANGE-CAUSE
1         <none>
2         <none>

$ kubectl describe deployment python-backend -n hc1kdw | sed -n '/^StrategyType/,/^RollingUpdateStrategy/p;/^Events/,$p'
StrategyType:           RollingUpdate
MinReadySeconds:        0
RollingUpdateStrategy:  25% max unavailable, 25% max surge
Events:
  Type    Reason             Age                From                   Message
  ----    ------             ----               ----                   -------
...
  Normal  ScalingReplicaSet  38s                deployment-controller  Scaled up replica set python-backend-75ff86db7c to 1
  Normal  ScalingReplicaSet  27s                deployment-controller  Scaled down replica set python-backend-57cccf4846 to 1 from 2
  Normal  ScalingReplicaSet  27s                deployment-controller  Scaled up replica set python-backend-75ff86db7c to 2 from 1
  Normal  ScalingReplicaSet  15s                deployment-controller  Scaled down replica set python-backend-57cccf4846 to 0 from 1

$ for i in 1 2 3 4; do curl -s http://10.254.0.88:30973/api/info; done
{"hostname":"python-backend-75ff86db7c-lkd97","version":"2.0"}
{"hostname":"python-backend-75ff86db7c-xgjdm","version":"2.0"}
{"hostname":"python-backend-75ff86db7c-xgjdm","version":"2.0"}
{"hostname":"python-backend-75ff86db7c-lkd97","version":"2.0"}

$ curl -s http://10.254.0.88:30973/api/message
{"application":"Kubernetes homework","message":"Hello from Python, version 2.0!"}
```

Kubernetes created a new ReplicaSet and replaced the Pods one by one: a new Pod was started, and an old Pod was only terminated after the new one became ready. All 40 requests sent during the rollout returned HTTP 200, and for a few seconds the answers came from both versions.

### 10.4 Screenshots

The screenshots were taken in a second run on the Helm-deployed application (2026-12-11, 16:36 to 16:48), so the Pod names differ from the outputs above. The browser reached the frontend NodePort through an SSH tunnel (`localhost:30973`). The terminal images show the output of commands that were run live on the cluster, rendered as images.

**The working Nginx frontend**

![Frontend page served by Nginx](screenshots/01-frontend.png)

**Successful communication with the Python backend** (after clicking "Get backend message" and "Run CPU-intensive calculation")

![Backend message shown on the frontend](screenshots/02-backend-message.png)

![Result of the CPU-intensive calculation shown on the frontend](screenshots/05-backend-compute.png)

**Two different Python backend hostnames** (two clicks on "Get backend info")

![Backend info answered by the first Pod](screenshots/03-backend-info-1.png)

![Backend info answered by another Pod](screenshots/04-backend-info-2.png)

**CPU consumption during load generation** (initial load-generator values, five backend replicas)

![kubectl get hpa and kubectl top pods under load](screenshots/06-cpu-under-load.png)

**HPA scaling from two to five replicas** (after the installation, under the initial load-generator values)

![HPA scaling up from two to five replicas](screenshots/07-hpa-scale-up.png)

**HPA scaling back to two replicas** (after the load generator was stopped by scaling its Deployment to zero)

![HPA scaling down from five to two replicas](screenshots/08-hpa-scale-down.png)

**Successful Helm installation**

![Helm installation with deploy.sh](screenshots/09-helm-install.png)

**Successful Helm upgrade** (request interval changed from 1 to 10 seconds in `values.yaml`)

![Helm upgrade with deploy.sh](screenshots/10-helm-upgrade.png)

After the last screenshot the original `values.yaml` was restored with another `./deploy.sh` (revision 3).
