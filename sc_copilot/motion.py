"""How things move in Nexus: easing curves, gliding values and the frame-rate governor. Pure logic, no Qt.

Telemetry arrives about four times a second. A `Glide` turns those steps into continuous movement: a critically damped
spring, solved exactly, so it never overshoots and looks the same at any frame rate.
"""
import math


def clamp(k):return max(0.0,min(1.0,k))
def ease_out(k):return 1-(1-clamp(k))**3
def ease_in_out(k):k=clamp(k);return k*k*(3-2*k)
def mix(a,b,k):return a+(b-a)*k


class Glide:
    """One number that follows a target. `settle` is roughly how many seconds it takes to arrive; `wrap` is the size of
    a circular range (360 for a heading), so it always turns the short way round."""
    def __init__(self,settle=0.45,wrap=None):self.rate=5.0/settle;self.wrap=wrap;self.reset()
    def reset(self):self.value=None;self.speed=0.0

    def to(self,target,dt,snap=False):
        if target is None or not math.isfinite(target):self.reset();return None
        if self.value is None or snap:self.value=float(target);self.speed=0.0;return self.value
        if dt<=0:return self.value
        gap=self.value-target
        if self.wrap:gap=(gap+self.wrap/2)%self.wrap-self.wrap/2
        decay=math.exp(-self.rate*min(dt,10.0));push=self.speed+self.rate*gap
        self.speed=(self.speed-self.rate*push*dt)*decay;self.value=target+(gap+push*dt)*decay
        if self.wrap:self.value%=self.wrap
        return self.value


class Glides:
    """Named glides for one display: `glides('speed',200,dt)`."""
    def __init__(self,settle=0.45):self.settle=settle;self.items={}
    def __call__(self,key,target,dt,snap=False,*,settle=None,wrap=None):
        item=self.items.get(key)
        if item is None:item=self.items[key]=Glide(settle or self.settle,wrap)
        return item.to(target,dt,snap)
    def reset(self):self.items.clear()


class Pacer:
    """Keeps drawing cheap next to the game: 60 frames a second while a frame is quick to draw, 30 or 20 when it is not.
    It only speeds up again well below the limit, so the rate does not flip back and forth."""
    STEPS=((16,7.0),(33,14.0),(50,math.inf))   # (interval in ms, slowest average paint in ms allowed at that rate)
    def __init__(self):self.step=0;self.average=0.0;self.frames=0
    @property
    def interval(self):return self.STEPS[self.step][0]

    def frame(self,paint_ms):
        """Report how long the last paint took; returns the interval to use now."""
        self.average+=(min(paint_ms,200.0)-self.average)*0.1;self.frames+=1
        if self.frames>=30:   # Judge a run of frames, never one slow one.
            if self.average>self.STEPS[self.step][1]:self.step+=1;self.frames=0
            elif self.step and self.average<self.STEPS[self.step-1][1]*0.6:self.step-=1;self.frames=0
        return self.interval
