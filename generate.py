"""Create fictional clinic data for a fixed Sydney demo week in May (UTC+10)."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json

zone = timezone(timedelta(hours=10))
monday = date(2027, 5, 3)
def stamp(day, hour):
    return datetime(2027,5,3,hour,tzinfo=zone)+timedelta(days=day)

clients, guardians, links, appointments, waitlist = [], [], [], [], []
for i in range(1,41):
    cid = f"C{i:02}"
    clients.append(dict(id=cid,name=f"Demo Child {i:02}",dob=date(2016+i%7,1+i%12,1+i%27).isoformat(),
                        status="active" if i<=30 else "waiting",therapist="OT1" if i<=30 else None))
    if i!=2:
        guardians.append(dict(id=f"G{i:02}",name=f"Demo Guardian {i:02}",email=f"g{i}@example.invalid"))
    links.append(dict(client=cid,guardian="G01" if i==2 else f"G{i:02}",primary=True))
guardians.append(dict(id="G41",name="Demo Guardian 41",email="g41@example.invalid"))
links.append(dict(client="C01",guardian="G41",primary=False))
for d in range(5):
    for h in (9,10,11,13,15,16):
        i = len(appointments)+1
        start=stamp(d,h)
        status = {4:"Cancelled",9:"NoShow"}.get(i,"Completed" if i<=14 else "Confirmed")
        appointments.append(dict(id=f"A{i:02}",client=f"C{i:02}",therapist="OT1",room="R1",
            start=start.isoformat(),end=(start+timedelta(hours=1)).isoformat(),status=status))
for i, (day,lo,hi) in enumerate([(3,15,17),(3,16,17),(3,16,17),(3,15,16),(4,16,17),
                               (3,9,12),(1,9,17),(2,13,17),(5,9,12),(3,14,17)],31):
    waitlist.append(dict(id=f"W{i}",client=f"C{i}",iso_weekday=day,from_hour=lo,to_hour=hi,
                         minutes=60,site="S1",status="Paused" if i==33 else "Waiting",
                         enquired=(monday-timedelta(days=50-i)).isoformat()))
data=dict(as_of=stamp(2,12).isoformat(),timezone="Australia/Sydney",site="S1",room="R1",
          therapist="OT1",clients=clients,guardians=guardians,client_guardians=links,
          appointments=appointments,waitlist=waitlist)
Path(__file__).with_name("clinic.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
