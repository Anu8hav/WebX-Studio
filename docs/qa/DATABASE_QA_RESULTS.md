\# Database QA Testing Results



\*\*Project:\*\* Site Studio (webXstudio)  

\*\*Testing date:\*\* 20 December 2026  

\*\*QA branch:\*\* qa/frontend-and-database-testing  

\*\*Area:\*\* Database and Migration Testing



\## 1. Objective



Validate database migration integrity and execute database acceptance tests covering schema, security, data isolation, and integrity.



\## 2. Test Environment



\- Operating System: Windows Personal VM

\- Python: 3.12.10

\- Docker Desktop: 4.103.0

\- Docker Engine CLI: 29.10.2

\- WSL: Version 2



\## 3. Test Results



| Test | Result | Details |

|---|---|---|

| Original schema checksum | PASS | Verification completed. |

| Migration checksums 0001–0005 | PASS | LF-canonical checksum verification completed. |

| PostgreSQL container startup | BLOCKED | Docker daemon unavailable. |

| Database acceptance suites | NOT EXECUTED | Runner stopped before database tests. |

| RBAC/RLS | NOT EXECUTED | Requires PostgreSQL environment. |

| Workspace isolation | NOT EXECUTED | Requires PostgreSQL environment. |

| Authentication role isolation | NOT EXECUTED | Requires PostgreSQL environment. |

| Worker authorization | NOT EXECUTED | Requires PostgreSQL environment. |

| Privacy lifecycle controls | NOT EXECUTED | Requires PostgreSQL environment. |

| Concurrent connection tests | NOT EXECUTED | Requires PostgreSQL environment. |



\## 4. Successful Verification



The runner printed:



`PASS: original schema and migrations 0001-0005 LF-canonical checksums`



This confirms checksum verification only. It does not confirm that migrations were applied successfully to PostgreSQL.



\## 5. Environment Blocker



Docker CLI was installed, but its Linux engine could not start.



The `docker info` command returned:



`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`



WSL 2 installation completed, but installing a Linux distribution failed with:



`HCS\_E\_HYPERV\_NOT\_INSTALLED`



The Personal VM could not provide the virtualization capability required to initialize the WSL virtual machine.



The acceptance runner therefore stopped when it attempted to start a PostgreSQL Docker container.



\## 6. Impact



The following remain unverified:



\- PostgreSQL migration execution.

\- Database schema acceptance.

\- Row-Level Security and role-based access.

\- Workspace and user data isolation.

\- Worker authorization.

\- Privacy lifecycle operations.

\- Concurrent database connections.



\## 7. Recommended Next Actions



1\. Run the acceptance tests in an approved environment with working Docker Engine and PostgreSQL 16 support.

2\. Ask the VM administrator whether nested virtualization can be enabled.

3\. Capture the complete test output from the working environment.

4\. Update this report with the individual suite results.



\## 8. Overall Summary



The original schema and migrations 0001–0005 passed LF-canonical checksum verification.



The remaining database acceptance tests could not execute because Docker's Linux engine was unavailable. WSL reported `HCS\_E\_HYPERV\_NOT\_INSTALLED`.



This is an environment blocker, not a confirmed database defect. Database acceptance testing remains incomplete.

