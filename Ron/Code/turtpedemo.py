from turtle import Turtle
import turtle as t
from random import random
print(help(t))
t.begin_fill()
for i in range(100):
    steps = int(random() * 100)
    angle = int(random() * 360)
    t.right(angle)
    t.fd(steps)
t.home()
t.end_fill()

t.mainloop()
