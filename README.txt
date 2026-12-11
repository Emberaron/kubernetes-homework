7.3 Fault tolerance - explanation

What is the role of a Deployment?
A Deployment describes the desired state of a group of identical Pods: the Pod template (image, environment, probes, resources) and the number of replicas. It does not run Pods itself. It creates and owns ReplicaSets, and when the Pod template changes it performs a rolling update by creating a new ReplicaSet and gradually scaling the old one down. It also keeps the rollout history, which makes rollbacks possible.

What is the role of a ReplicaSet?
A ReplicaSet makes sure that the requested number of Pods matching its label selector is running at all times. Its controller continuously compares the number of existing Pods with spec.replicas and creates or deletes Pods to remove the difference. Each revision of a Deployment has its own ReplicaSet.

What is the role of a Service?
A Service gives a stable virtual IP address and DNS name (for example python-backend) to a changing set of Pods selected by labels. Kubernetes keeps the list of endpoints behind the Service up to date, and only Pods that pass their readiness probe receive traffic. Clients such as Nginx and the load generator therefore never need to know Pod IP addresses.

Why does deleting a Pod not permanently break the application?
A Pod is not the desired state, only one instance of it. When a Pod is deleted, the ReplicaSet controller sees that fewer Pods exist than requested and immediately creates a replacement from the Pod template. The Service removes the deleted Pod from its endpoints and adds the new one when it becomes ready. The Python backend has at least two replicas, so the remaining replica keeps serving requests in the meantime. The Nginx frontend has one replica, so it is unavailable for the few seconds until the replacement Pod is ready, and then it works again without any manual action.

What happens to the HPA replica count when a Python Pod is deleted?
Nothing changes in the desired replica count. The HPA writes its decision into spec.replicas of the Deployment, and deleting a Pod does not modify that value. The number of running Pods drops by one for a short time, then the ReplicaSet creates a new Pod and the count returns to the value chosen by the HPA. The HPA only changes the replica count when the measured CPU utilization moves away from the target.
