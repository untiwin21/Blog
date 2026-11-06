import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle, Polygon, Circle, Arc
from pathlib import Path
out=Path(__file__).resolve().parents[1]/'src/content/posts/me/solid-mechanics/images'
out.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white','savefig.facecolor':'white','mathtext.fontset':'dejavusans'})
blue='#2563eb'; red='#dc6042'; grey='#64748b'; fill='#dbeafe'
def save(fig,name):
 fig.savefig(out/f'{name}.png',dpi=190,bbox_inches='tight',pad_inches=.25);plt.close(fig)
def plane(ax,xlim,ylim):
 ax.set_aspect('equal');ax.set_xlim(*xlim);ax.set_ylim(*ylim);ax.axis('off');ax.annotate('',(xlim[1],0),(xlim[0],0),arrowprops=dict(arrowstyle='->',color=grey));ax.annotate('',(0,ylim[1]),(0,ylim[0]),arrowprops=dict(arrowstyle='->',color=grey));ax.text(xlim[1]-.2,-.25,'$x$');ax.text(-.25,ylim[1]-.15,'$y$')
def dim(ax,p,q,label,offset=(0,0)):
 ax.annotate('',q,p,arrowprops=dict(arrowstyle='<->',color=grey,lw=1));ax.text((p[0]+q[0])/2+offset[0],(p[1]+q[1])/2+offset[1],label,ha='center',va='center',color=grey,bbox=dict(facecolor='white',edgecolor='none',pad=1))
# 1 horizontal strips
fig,axs=plt.subplots(1,2,figsize=(10,4))
for ax in axs:plane(ax,(-.6,4.5),(-.5,3.8))
ax=axs[0];ax.add_patch(Polygon([(0,0),(4,0),(2,3)],fc=fill,ec=blue,lw=2));ax.add_patch(Polygon([(0.8,1.2),(3.2,1.2),(3.067,1.4),(.933,1.4)],fc=red));ax.text(2,1.65,r'$dA=f(y)\,dy$',ha='center');dim(ax,(.867,1.05),(3.133,1.05),'$f(y)$',(0,-.27));dim(ax,(-.35,0),(-.35,1.3),'$y$',(-.15,0));ax.annotate('$dy$',(3.13,1.3),(3.7,1.9),arrowprops=dict(arrowstyle='->',color=grey));ax.text(2,-.43,'$b$',ha='center');ax.text(2.2,3.05,'$h$');ax.set_title('Horizontal strip: same $y$')
ax=axs[1];ax.add_patch(Polygon([(0,0),(4,0),(2,3)],fc=fill,ec=blue,lw=2));ax.plot(2,1,'o',color=red);ax.text(2.2,1.05,r'$C=(b/2,h/3)$');ax.plot([0,2],[1,1],':',color=grey);ax.plot([2,2],[0,1],':',color=grey);ax.set_title('First moment / total area = centroid')
save(fig,'first-moment-strips')
# 2 composite accurate L two rects
fig,ax=plt.subplots(figsize=(7,4.3));plane(ax,(-.7,6.6),(-.5,4.8));ax.add_patch(Rectangle((0,0),6,1,fc=fill,ec=blue,lw=2));ax.add_patch(Rectangle((0,1),2,3,fc='#fef3c7',ec='#d39a14',lw=2));ax.plot(3,.5,'o',c=blue);ax.text(3.2,.35,r'$C_1=(3,0.5)$');ax.plot(1,2.5,'o',c='#b7791f');ax.text(1.2,2.5,r'$C_2=(1,2.5)$');ax.plot(2,1.5,'o',c=red,ms=9);ax.text(2.2,1.55,r'$C=(2,1.5)$',c=red);ax.text(4,3.65,r'$A_1=6\times1=6$'+'\n'+r'$A_2=2\times3=6$',ha='center',linespacing=1.8);ax.text(5.8,1.15,'1');ax.text(2.1,3.8,'4');ax.text(2.1,-.3,'2');ax.text(6,-.3,'6');ax.set_title('Composite area: use one common coordinate system');save(fig,'composite-centroid')
# 3 same area rectangles
fig,axs=plt.subplots(1,2,figsize=(10,4.6))
for ax,b,h in zip(axs,[8,2],[2,8]):
 plane(ax,(-5,5),(-5,5));ax.add_patch(Rectangle((-b/2,-h/2),b,h,fc=fill,ec=blue,lw=2));ax.axhline(0,c=grey,ls='--',lw=1);dim(ax,(-b/2,-h/2-.45),(b/2,-h/2-.45),f'$b={b}$',(0,-.4));ax.set_title(rf'$b={b},\ h={h}$');ax.text(0,-6.1,rf'$A=16,\quad I_x={b*h**3/12:.2f}$',ha='center',color=blue,fontsize=14)
fig.suptitle('Same area and centroid; different second moments',y=1.02);save(fig,'section-orientation')
# 4 external beam vs section in 2 panels avoiding unreliable 3d
fig,axs=plt.subplots(1,2,figsize=(10,4.5));ax=axs[0];ax.set_xlim(-.7,6.3);ax.set_ylim(-2.3,2);ax.axis('off');ax.add_patch(Rectangle((0,-.4),5,.8,fc=fill,ec=blue,lw=2));ax.plot([0,0],[-1,1],c=grey,lw=5);ax.annotate('',(5,-1.7),(5,.2),arrowprops=dict(arrowstyle='->',lw=2,color=red));ax.text(5.2,-1.4,'$F$');dim(ax,(0,1),(5,1),'$L$',(0,.3));ax.annotate('',(6,0),(.5,0),arrowprops=dict(arrowstyle='->',color=grey));ax.text(6,-.3,'$z$');ax.plot([2,2],[-.75,.75],ls='--',c=red);ax.text(2,-1.3,'cut');ax.text(1.7,1.65,r'$|M_x(0)|=FL$',ha='center');ax.set_title('Side view: external load')
ax=axs[1];plane(ax,(-2.8,3.5),(-2.4,2.6));ax.add_patch(Rectangle((-1.5,-1.8),3,3.6,fc=fill,ec=blue,lw=2));ax.plot([-2.3,2.3],[0,0],ls='--',c=grey);ax.add_patch(Rectangle((.6,1.05),.3,.3,fc=red));dim(ax,(2.1,0),(2.1,1.2),'$y$',(.3,0));ax.text(.95,1.35,'$dA$');ax.text(0,-2.15,'$z$: out of page',ha='center');ax.set_title('Cross-section: internal stress')
fig.tight_layout(w_pad=3);save(fig,'beam-vs-section')
# 5 strain and moment double y
fig,axs=plt.subplots(1,3,figsize=(11,4.3))
y=np.linspace(-2,2,200)
for ax in axs:ax.axhline(0,c=grey,lw=1);ax.axvline(0,c=grey,lw=1);ax.set_ylim(-2.4,2.4);ax.set_yticks([-2,0,2]);ax.set_yticklabels(['$-c$','0','$c$']);ax.set_ylabel('$y$');ax.grid(alpha=.15)
axs[0].plot(-y,y,c=blue,lw=2);axs[0].set_xlabel(r'$\epsilon_z=-\kappa y$');axs[0].set_title('1. Strain grows with $y$')
axs[1].plot(-y,y,c=red,lw=2);axs[1].set_xlabel(r'$\sigma_z=-E\kappa y$');axs[1].set_title('2. Stress grows with $y$')
axs[2].plot(y*y,y,c=blue,lw=2);axs[2].fill_betweenx(y,0,y*y,color=fill);axs[2].set_xlabel(r'$|dM_x|/(E|\kappa|dA)=y^2$');axs[2].set_title('3. Another $y$: moment arm')
fig.tight_layout();save(fig,'bending-square')
# 6 radius RMS discrete schematic
fig,axs=plt.subplots(1,2,figsize=(10,4.2))
for ax in axs:ax.set_xlim(-3.2,3.2);ax.set_ylim(-2.9,2.9);ax.axis('off');ax.axhline(0,c=grey);ax.text(2.9,-.35,'$x$')
ax=axs[0]
for x,y0 in [(-2,.5),(-.7,1.5),(.7,-.5),(2,-1.5)]:ax.scatter(x,y0,s=330,c=blue);dim(ax,(x+.4,0),(x+.4,y0),f'${abs(y0)}$',(.25,0))
ax.set_title('Four equal area elements $A/4$');ax.text(0,-2.55,r'$I_x/A=(0.5^2+1.5^2+0.5^2+1.5^2)/4=1.25$',ha='center',fontsize=11)
ax=axs[1];r=np.sqrt(1.25)
ax.hlines([r,-r],-2,2,color=blue,lw=9);dim(ax,(2.5,0),(2.5,r),'$r_x$',(.3,0));ax.text(0,r+.4,'$A/2$',ha='center');ax.text(0,-r-.6,'$A/2$',ha='center');ax.set_title('Equivalent distance for $I_x$ only');ax.text(0,-2.55,r'$r_x=\sqrt{1.25}\approx1.118,\qquad I_x=Ar_x^2$',ha='center',fontsize=12)
fig.tight_layout();save(fig,'gyration-rms')
# 7 polar distance
fig,axs=plt.subplots(1,2,figsize=(10,4.3));ax=axs[0];plane(ax,(-2.6,3),(-2.6,3));ax.add_patch(Circle((0,0),2.2,fc=fill,ec=blue,lw=2));ax.plot([0,1.2],[0,1.4],c=red,lw=2);ax.plot([1.2,1.2],[0,1.4],ls='--',c=grey);ax.plot([0,1.2],[1.4,1.4],ls='--',c=grey);ax.add_patch(Rectangle((1.1,1.3),.2,.2,fc=red));ax.text(.35,.9,'$r$');ax.text(.6,-.3,'$x$');ax.text(1.45,.65,'$y$');ax.text(1.4,1.65,'$dA$');ax.text(-.3,-.3,'$O$');ax.set_title(r'$r^2=x^2+y^2$')
ax=axs[1];ax.set_aspect('equal');ax.axis('off');ax.set_xlim(-2.6,2.6);ax.set_ylim(-2.6,2.6);ax.add_patch(Circle((0,0),2.2,fc=fill,ec=blue,lw=2));ax.add_patch(Circle((0,0),1.9,fc='white',ec=blue,lw=1));ax.add_patch(Arc((0,0),3.1,3.1,theta1=10,theta2=290,color=red,lw=2));ax.annotate('',(.56,-1.45),(.1,-1.54),arrowprops=dict(arrowstyle='->',color=red,lw=2));ax.plot(0,0,'o',c=grey);ax.text(.15,.1,'$z$');ax.text(-.15,-.3,'$O$');dim(ax,(0,0),(2.2,0),'$R_o$',(0,.3));ax.text(0,-2.55,r'$J_O=\frac{\pi}{2}(R_o^4-R_i^4)$',ha='center');ax.set_title('Circular shaft: torsion about $z$');fig.tight_layout();save(fig,'polar-distance')
# 8 parallel axes
fig,ax=plt.subplots(figsize=(8,4.8));plane(ax,(-.6,6.5),(-.5,4.7));ax.add_patch(Rectangle((1.2,1.1),3.5,2.4,fc=fill,ec=blue,lw=2));yc=2.3;ax.plot([-.1,6],[yc,yc],ls='--',c=blue);ax.text(5.8,yc+.2,'$x_C$');ax.plot(2.95,yc,'o',c=blue);ax.text(2.65,yc-.35,'$C$');ax.add_patch(Rectangle((3.7,2.9),.25,.2,fc=red));ax.text(3.95,3.2,'$dA$');dim(ax,(5.3,0),(5.3,yc),'$d_y$',(.35,0));dim(ax,(4.3,yc),(4.3,3),'$y_C$',(.35,0));dim(ax,(.5,0),(.5,3),'$y=y_C+d_y$',(-.45,0));ax.set_title(r'$I_x=I_{x_C}+Ad_y^2$');save(fig,'parallel-axes')
