import schedule
import time

def job(message='stuff'):
    print("I'm working on:", message)

schedule.every(10).minutes.do(job,message="10 minute task")
schedule.every(5).to(10).days.do(job, message="10 day taks")
schedule.every().hour.do(job, message="hourly task")
schedule.every().day.at("10:30").do(job,message="10L30am task:")

while True:
    schedule.run_pending()
    time.sleep(1)