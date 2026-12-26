from datetime import datetime
def make_report(title,body):
    return f"# {title}\n\nGenerated: {datetime.utcnow().isoformat()} UTC\n\n{body}\n"
