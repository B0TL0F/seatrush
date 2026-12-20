# SeatRush: event ticket booking

A small microservices application built to practise DevOps: people pick a seat, hold it, pay
(pretend payment, no real money) and get a ticket, while many others try to do the same.

| Tier | Component | Job |
|---|---|---|
| Web | `web` (nginx) | event list, seat map, checkout |
| Services | `event-api` | events and seat availability |
| Services | `booking-api` | holds a seat, queues the payment |
| Services | `payment-worker` | processes payments from the queue |
| Services | `ticket-worker` | issues ticket codes, releases expired holds |
| Data | PostgreSQL | events, seats, bookings |
| Data | queues `payments`, `tickets` | Azure Service Bus in Azure; a database table on your PC |

```
browser -> web -> event-api ---------------------------------------------> PostgreSQL
              \-> booking-api -> [payments] -> payment-worker -> [tickets] -> ticket-worker
```

**Rules the code guarantees:** one seat is never sold twice; a hold lasts 5 minutes; a failed
payment frees the seat; a repeated queue message changes nothing; a message that keeps failing is set aside.

## Run on your PC
```bash
docker compose up -d --build     # http://localhost:8090
```
Try it:
```bash
python loadtest/rush.py --one-seat          # 200 people, one seat
python loadtest/rush.py --buyers 400        # a rush; watch: docker compose logs -f payment-worker
docker compose stop payment-worker          # bookings wait in the queue...
docker compose start payment-worker         # ...and finish when it returns
docker compose down -v                      # stop and reset the data
```

## Tests
```bash
docker compose up -d db
python -m venv .venv && .venv/Scripts/pip install -r tests/requirements.txt   # Linux/macOS: .venv/bin
.venv/Scripts/python -m pytest -q tests
```

## Limits (on purpose, for a lab)
No user accounts and no real payments. A booking is found by its random ID.
The Service Bus code path can only be exercised in Azure.

## Continue on another computer

```bash
git clone https://github.com/B0TL0F/seatrush.git
cd seatrush
cp seatrush.env.example ~/seatrush.env      # then set SFX (see PROGRESS.md)
echo 'source ~/seatrush.env' >> ~/.bashrc
```

1. Install the tools in Phase 1.1 of `docs/SeatRush Azure Setup Guide.pdf`, then run `az login`.
2. Read `PROGRESS.md` to see which phase is next.
3. Once the cluster exists: `az aks get-credentials -g $RG -n $AKS` and `kubelogin convert-kubeconfig -l azurecli`.
4. If your public IP changed, add the new one to the Key Vault firewall (Portal > Key vault > Networking).

`seatrush.env` also needs the three group IDs, for example:
`az ad group show -g grp-seatrush-admins --query id -o tsv` (likewise `-developers` and `-readers`).

Azure resources and secrets stay in Azure; nothing needs copying from the old computer.

Rebuild the documents: `python docs/diagrams/generate.py` (needs draw.io desktop) and `python docs/guide/build.py` (`pip install reportlab`).
