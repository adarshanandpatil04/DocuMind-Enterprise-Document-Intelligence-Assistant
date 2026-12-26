import psutil
def system_metrics():
    m=psutil.virtual_memory()
    return {"cpu_percent":psutil.cpu_percent(interval=.15),"ram_percent":m.percent,"ram_available_gb":round(m.available/1024**3,2)}
