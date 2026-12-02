"""
clipping.jobs — One job list for the slow work of every app (upgrade phase 6).

  store.py    the list itself, in the shared ``clipping.db`` (survives a restart)
  runners.py  how each kind of job is done: a Studio run, an edit's export, a download
  worker.py   does the jobs one after another, at low priority, keeping the laptop awake;
              ``python -m clipping.jobs.worker`` (the Jobs window starts it for you)
  tonight.py  "Work tonight": the start time, the worker started in the background,
              and the morning report
  watch.py    the watch folder: a video dropped in it becomes a Studio job
"""
