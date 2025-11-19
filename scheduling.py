def gantt_chart_fcfs(processes):
    timeline = 0
    print("Gantt Chart (FCFS):")
    for p in processes:
        print(f"Thread-{p['pid']} |", end=" ")
        timeline += p['burst']
    print(f"[Time: {timeline}]")

def gantt_chart_rr(processes, quantum=3):
    time = 0
    from collections import deque
    ready = deque(processes)
    print("Gantt Chart (RR):")
    while ready:
        p = ready.popleft()
        exec_time = min(p['burst'], quantum)
        print(f"Thread-{p['pid']}({exec_time}) |", end=" ")
        time += exec_time
        p['burst'] -= exec_time
        if p['burst'] > 0:
            ready.append(p)
    print(f"[Time: {time}]")

def gantt_chart_priority(processes):
    timeline = 0
    sorted_ps = sorted(processes, key=lambda x:x['priority'])
    print("Gantt Chart (Priority):")
    for p in sorted_ps:
        print(f"T{p['pid']}[P={p['priority']}] |", end=" ")
        timeline += p['burst']
    print(f"[Time: {timeline}]")
