from pmoa.portfolio_optimizer import optimize

tasks = [
    {"id":"critical","value":100,"capability":"code"},
    {"id":"research","value":40,"capability":"research"},
    {"id":"normal","value":10,"capability":"code"},
    {"id":"dependent","value":200,"capability":"code","depends":["critical"]},
]
agents = [
    {"id":"a","capacity":1,"capabilities":["code"],"verified_free":True},
    {"id":"b","capacity":1,"capabilities":["research"],"verified_free":True},
    {"id":"c","capacity":1,"capabilities":["code"],"verified_free":False},
]
assert set(optimize(tasks,agents)) == {("critical","a"),("research","b")}
assert optimize(tasks,agents,blocked=["a"]) == [("research","b")]
assert set(optimize(tasks,agents,completed=["critical"])) == {("dependent","a"),("research","b")}
print("Three portfolio scenarios passed")
