import turtle
import math

# ------------------------------------------------------------
#  A python reading a book about Python
# ------------------------------------------------------------

screen = turtle.Screen()
screen.setup(900, 700)
screen.bgcolor("moccasin")
screen.title("A Python reading a book")

t = turtle.Turtle()
t.hideturtle()
screen.tracer(0)   # comment this out (and screen.update() at the end)
                   # to watch the picture being drawn

# ---------- helpers -----------------------------------------

def circle_at(x, y, r, fill, outline=None, width=2):
    t.penup(); t.goto(x, y - r); t.setheading(0); t.pendown()
    t.pensize(width)
    t.color(outline, fill) if outline else t.color(fill)
    t.begin_fill(); t.circle(r); t.end_fill()

def ring(x, y, r, color, width=2):
    t.penup(); t.goto(x, y - r); t.setheading(0); t.pendown()
    t.pensize(width); t.pencolor(color)
    t.circle(r)

def ellipse_at(cx, cy, a, b, fill, outline=None, width=2):
    t.penup(); t.goto(cx + a, cy); t.pendown()
    t.pensize(width)
    t.color(outline, fill) if outline else t.color(fill)
    t.begin_fill()
    for i in range(73):
        ang = 2 * math.pi * i / 72
        t.goto(cx + a * math.cos(ang), cy + b * math.sin(ang))
    t.end_fill()

def polygon(points, fill, outline=None, width=2):
    t.penup(); t.goto(points[0]); t.pendown()
    t.pensize(width)
    t.color(outline, fill) if outline else t.color(fill)
    t.begin_fill()
    for p in points[1:]:
        t.goto(p)
    t.goto(points[0])
    t.end_fill()

def line(x1, y1, x2, y2, color, width=2):
    t.penup(); t.goto(x1, y1); t.pendown()
    t.pensize(width); t.pencolor(color)
    t.goto(x2, y2)

def polyline(points, color, width=2):
    t.penup(); t.goto(points[0]); t.pendown()
    t.pensize(width); t.pencolor(color)
    for p in points[1:]:
        t.goto(p)

# ---------- scenery -----------------------------------------

def draw_sun():
    circle_at(370, 275, 26, "#FFD43B", "#E0A800", 2)
    for k in range(8):
        a = math.radians(45 * k + 22.5)
        line(370 + 32 * math.cos(a), 275 + 32 * math.sin(a),
             370 + 46 * math.cos(a), 275 + 46 * math.sin(a), "#FFD43B", 3)

def closed_book(x, y, w, h, fill, edge):
    polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, edge, 2)
    line(x + w - 6, y + 2, x + w - 6, y + h - 2, "white", 3)  # page edges
    line(x + 3, y + 2, x + 3, y + h - 2, edge, 2)             # spine

# ---------- the python --------------------------------------

BODY = "#3776AB"   # python-logo blue
SPOT = "#FFD43B"   # python-logo yellow

def bezier(p0, p1, p2, s):
    x = (1-s)**2*p0[0] + 2*s*(1-s)*p1[0] + s**2*p2[0]
    y = (1-s)**2*p0[1] + 2*s*(1-s)*p1[1] + s**2*p2[1]
    return x, y

def draw_snake():
    # wavy body: overlapping circles along a sine wave
    pts = []
    N = 60
    for i in range(N + 1):
        s = i / N
        x = -330 + 430 * s
        y = -105 + 16 * math.sin(3 * math.pi * s)
        r = 4 + 24 * (1 - (1 - s) ** 2)      # tapered tail
        pts.append((x, y, r))
        circle_at(x, y, r, BODY)
    # neck curves up off the ground toward the head
    P0, P1, P2 = (100, -105), (205, -100), (190, 35)
    for i in range(31):
        s = i / 30
        x, y = bezier(P0, P1, P2, s)
        circle_at(x, y, 27 - 12 * s, BODY)
    # yellow spots along the back
    for i in range(6, N, 7):
        x, y, r = pts[i]
        circle_at(x, y, r * 0.42, SPOT)
    for s in (0.3, 0.55):
        x, y = bezier(P0, P1, P2, s)
        circle_at(x, y, 8 - 3 * s, SPOT)

def draw_head():
    ellipse_at(188, 50, 32, 26, BODY)
    circle_at(210, 64, 4, SPOT)              # a couple of head spots
    circle_at(193, 70, 3, SPOT)
    # tongue flicking toward the book
    line(161, 37, 147, 23, "#D62828", 2)
    line(147, 23, 139, 27, "#D62828", 2)
    line(147, 23, 142, 15, "#D62828", 2)
    # reading glasses, eyes looking down at the book
    for gx in (176, 200):
        circle_at(gx, 56, 9, "white")
        circle_at(gx - 2, 52, 3, "black")
        ring(gx, 56, 9, "black", 3)
    line(185, 57, 191, 57, "black", 3)       # bridge
    line(167, 58, 157, 53, "black", 3)       # temples
    line(209, 58, 219, 53, "black", 3)
    # a happy little smile
    smile = [(188 + 13 * math.cos(math.radians(a)),
              52 + 13 * math.sin(math.radians(a))) for a in range(240, 301, 10)]
    polyline(smile, "#1E3A5F", 3)

# ---------- the book -----------------------------------------

def draw_open_book(cx=85, cy=-120):
    polygon([(cx - 70, cy + 24), (cx, cy + 2), (cx + 70, cy + 24),
             (cx + 62, cy - 18), (cx, cy - 34), (cx - 62, cy - 18)],
            "#8B5A2B", "#5C3A1E", 3)                       # cover
    polygon([(cx - 60, cy + 16), (cx, cy), (cx, cy - 12), (cx - 54, cy + 2)],
            "white", "#AAAAAA")                            # left page
    polygon([(cx + 60, cy + 16), (cx, cy), (cx, cy - 12), (cx + 54, cy + 2)],
            "white", "#AAAAAA")                            # right page
    line(cx, cy, cx, cy - 12, "#888888")                   # crease
    for yy, o1, o2 in ((6, 24, 50), (0, 6, 46), (-6, 6, 23)):   # text lines
        line(cx - o1, cy + yy, cx - o2, cy + yy, "#999999")
        line(cx + o1, cy + yy, cx + o2, cy + yy, "#999999")
    t.penup(); t.goto(cx, cy - 31); t.pencolor("#FFE873")
    t.write("PYTHON", align="center", font=("Arial", 8, "bold"))

def draw_bubble():
    circle_at(240, 95, 6, "white", "black")
    circle_at(258, 118, 9, "white", "black")
    ellipse_at(335, 175, 88, 34, "white", "black")
    t.penup(); t.goto(335, 168); t.pencolor("black")
    t.write("Sssso interesting...", align="center", font=("Arial", 13, "italic"))

# ---------- put it all together ------------------------------

line(-450, -150, 450, -150, "#8B7355", 4)     # ground
draw_sun()
closed_book(258, -150, 95, 13, "#B23A48", "#7A1F2B")   # a to-be-read pile
closed_book(268, -137, 80, 12, "#E08A3C", "#9C5A16")
draw_snake()
draw_head()
draw_open_book()
draw_bubble()

t.penup(); t.goto(0, -305); t.pencolor("#5C3A1E")
t.write("A Python reading a book about Python", align="center",
        font=("Georgia", 16, "italic"))

screen.update()
screen.exitonclick()
