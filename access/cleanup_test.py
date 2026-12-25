import sqlite3
c = sqlite3.connect('/var/lib/wl-access/access.db'); c.execute('pragma foreign_keys=on')
n1 = c.execute("delete from people where email like '%@test.invalid' or mobile like '9100000%'").rowcount
n2 = c.execute("delete from bots where slug like 'zz-%'").rowcount
n3 = c.execute("delete from invites where label like 'zz %' or label like 'Demo:%'").rowcount
n4 = c.execute("delete from otps").rowcount
c.execute("delete from audit where actor like '%@test.invalid' or detail like '%test.invalid%' or detail like '%zz-test%' or detail like '%zz test%' or detail like '%Demo%'")
c.commit(); print('cleanup people', n1, 'bots', n2, 'invites', n3, 'otps', n4)
