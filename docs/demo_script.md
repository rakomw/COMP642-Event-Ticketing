# 20-minute demo and presentation

| Minutes | Topic and evidence |
|---|---|
| 0–2 | Problem, users and admin workflows |
| 2–5 | Architecture and ER diagrams. Explain the user-to-event join path and authority boundaries. |
| 5–7 | Run SQL-1 through SQL-8. Point out the historical price snapshot in revenue queries. |
| 7–9 | Run M-1 through M-8 and the temporary-document CRUD script. Explain the nested speaker match. |
| 9–11 | Run the Redis proof and inspect TTL and views. Identify SQL, MongoDB and Redis in the cold request log. |
| 11–15 | Sign in as a buyer, purchase, check history, review the event, and inspect trending. Sign in as admin to show inventory, sales and activity. |
| 15–17 | Attempt a purchase above capacity. Run rollback and concurrency tests. |
| 17–20 | Present measured results and discuss TTL, invalidation, recovery, and the single-store alternative. |
| 20–25 | Questions |

Use the [README](../README.md) commands in order. For a live decline demonstration, use Swagger with the demo payment result `declined`, then show order history, inventory and the unchanged state in the rollback test.
