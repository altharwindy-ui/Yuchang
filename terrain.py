import cv2 as cv
import numpy as np

def boundaries(frame):
    # Fit long edges on pond surfaces independently of gaps in the path.
    gray=cv.cvtColor(frame[110:490],cv.COLOR_BGR2GRAY)
    edge=cv.Canny(cv.GaussianBlur(gray,(5,5),0),16,36)
    edge[:,510:770]=0
    edge[:,:210]=0
    edge[:,1070:]=0
    lines=cv.HoughLinesP(edge,1,np.pi/360,54,minLineLength=105,maxLineGap=12)
    if lines is None:return []
    out=[]
    for x,y,X,Y in lines[:,0].astype(float):
        if abs(X-x)<105 or abs(Y-y)>.39*abs(X-x):continue
        slope=(Y-y)/(X-x)
        out.append((round(110+y+slope*(640-x)),round(slope,2),int(x),int(X)))
    return out

def barrier(lines,fish):
    for y,s,x,_ in lines:
        if not 150<y<=444 or fish.cy>y+s*(fish.cx-640)+10:continue
        if any((x-640)*(a-640)<0 and abs(y-h)<17 and abs(s-k)<.065 for h,k,a,b in lines):
            return y
    return None
