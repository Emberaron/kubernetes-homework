# HC1KDWHW Helm chart

Helm chart for the two-tier web application: Nginx frontend, Python backend with an HPA, and a load generator.

## Resources

| Template | Resource |
| --- | --- |
| `python-deployment.yaml` | Deployment `python-backend` |
| `python-service.yaml` | ClusterIP Service `python-backend` |
| `python-hpa.yaml` | HorizontalPodAutoscaler `python-hpa` |
| `nginx-deployment.yaml` | Deployment `nginx-frontend` |
| `nginx-service.yaml` | NodePort Service `nginx-frontend` |
| `nginx-configmap.yaml` | ConfigMap `nginx-config` (Nginx configuration and HTML page) |
| `load-generator-deployment.yaml` | Deployment `python-load-generator` |
| `load-generator-configmap.yaml` | ConfigMap `load-generator-config` |

The namespace is not part of the chart. It is created by Helm with `--create-namespace`.

## Values

| Value | Default | Description |
| --- | --- | --- |
| `python.image.repository` | `emberaron/python-homework` | Python image, used by the backend and the load generator |
| `python.image.tag` | `"1.0"` | Python image tag |
| `python.replicas` | `2` | Initial number of backend replicas |
| `python.containerPort` | `5000` | Port of the Flask server |
| `python.service.type` | `ClusterIP` | Backend Service type |
| `python.service.port` | `8230` | Backend Service port |
| `python.resources.requests.cpu` | `100m` | Backend CPU request |
| `python.resources.limits.cpu` | `500m` | Backend CPU limit |
| `python.resources.requests.memory` | `128Mi` | Backend memory request |
| `python.resources.limits.memory` | `256Mi` | Backend memory limit |
| `hpa.minReplicas` | `2` | Minimum number of backend replicas |
| `hpa.maxReplicas` | `5` | Maximum number of backend replicas |
| `hpa.targetCPUUtilizationPercentage` | `50` | Average CPU utilization target |
| `nginx.image.repository` | `nginx` | Nginx image |
| `nginx.image.tag` | `"1.27"` | Nginx image tag |
| `nginx.replicas` | `1` | Number of Nginx replicas |
| `nginx.appName` | `Kubernetes homework` | Application name shown on the HTML page |
| `nginx.service.type` | `NodePort` | Frontend Service type |
| `nginx.service.port` | `80` | Frontend Service port |
| `nginx.service.nodePort` | `30973` | NodePort of the frontend |
| `nginx.resources.requests.cpu` | `50m` | Nginx CPU request |
| `nginx.resources.limits.cpu` | `250m` | Nginx CPU limit |
| `nginx.resources.requests.memory` | `64Mi` | Nginx memory request |
| `nginx.resources.limits.memory` | `128Mi` | Nginx memory limit |
| `loadGenerator.replicas` | `1` | Number of load-generator replicas |
| `loadGenerator.resources.requests.cpu` | `50m` | Load-generator CPU request |
| `loadGenerator.resources.limits.cpu` | `200m` | Load-generator CPU limit |
| `loadGenerator.resources.requests.memory` | `64Mi` | Load-generator memory request |
| `loadGenerator.resources.limits.memory` | `128Mi` | Load-generator memory limit |
| `loadGenerator.config.requestInterval` | `1` | Delay between request batches, in seconds |
| `loadGenerator.config.computeDuration` | `5` | Duration of each calculation, in seconds |
| `loadGenerator.config.concurrentRequests` | `3` | Number of simultaneous requests per batch |

The backend URL of the load generator and the upstream of Nginx are built from `python.service.port`.

The Nginx and load-generator Pod templates carry a checksum of their ConfigMap, so a `helm upgrade` that changes the configuration also restarts the affected Pods.

## Usage

```bash
helm lint ./helm/webapp
helm template webapp ./helm/webapp --namespace hc1kdw
helm upgrade --install webapp ./helm/webapp --namespace hc1kdw --create-namespace
helm uninstall webapp --namespace hc1kdw
```
