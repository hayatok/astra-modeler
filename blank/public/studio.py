"""Common orthographic figure studio. Top left pixel origin, +Z is up."""
from pathlib import Path
import sys,math,bpy
from mathutils import Vector
import _cycles
# (angle from front, elevation, vertical span, center Z, width at height 1024)
VIEWS={'front':(0,0,10.24,4.9,400),'side':(90,0,10.24,4.9,400),
       'portrait':(0,0,10.24/3.8,8.63,792),
       'three':(34,4,10.95,4.96,576),'rear':(-149,4,10.95,4.96,576),
       'bust':(-35,3,3.18,8.53,920),'profile':(87,0,3.18,8.53,920),
       'hands':(9,0,2.1,5.39,1950)}
def studio(view='front',height=1024,samples=8):
    a,e,span,zc,w=VIEWS[view]
    scene=bpy.context.scene
    for obj in list(scene.objects):
        if obj.type in {'LIGHT','CAMERA'}:bpy.data.objects.remove(obj,do_unlink=True)
    r=scene.render
    r.engine='CYCLES'
    s=scene.cycles
    s.samples=samples
    s.device='CPU'
    s.use_denoising=bool(getattr(_cycles,'with_openimagedenoise',False))
    s.use_adaptive_sampling=False
    s.seed=124
    s.max_bounces=4
    s.glossy_bounces=2
    s.diffuse_bounces=2
    s.transmission_bounces=3
    s.transparent_max_bounces=6
    r.resolution_percentage=100
    r.resolution_x=round(height*w/1024)
    r.resolution_y=height
    r.pixel_aspect_x=r.pixel_aspect_y=1.
    r.film_transparent=True
    r.use_border=False
    r.image_settings.file_format='PNG'
    r.image_settings.color_mode='RGBA'
    r.image_settings.color_depth='8'
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.view_settings.exposure=0
    scene.view_settings.gamma=1
    scene.world=bpy.data.worlds.new('Ivory studio')
    scene.world.use_nodes=True
    bg=scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value=(.94,.956,1.,1.)
    bg.inputs[1].default_value=.53
    def area(title,p,power,size,color,z):
        lamp=bpy.data.lights.new(title,'AREA')
        lamp.energy=power
        lamp.shape='DISK'
        lamp.size=size
        lamp.color=color
        o=bpy.data.objects.new(title,lamp)
        scene.collection.objects.link(o)
        o.location=p
        o.rotation_euler=(Vector((0,0,z))-Vector(p)).to_track_quat('-Z','Y').to_euler()
    area('Key',(-6.5,-9,13.5),2450,7.0,(1.,.92,.87),6.8)
    area('Portrait fill',(5.0,-8,8.5),1480,6.3,(.92,.96,1.),7.5)
    area('Silk',(3.5,4,11.5),3020,5.1,(.91,.91,1.),7.3)
    area('Bounce',(-1.6,-7.,2.),630,5.5,(1.,.94,.87),5.5)
    target=Vector((0.,0.,zc))
    a,e=map(math.radians,(a,e))
    axis=Vector((math.sin(a)*math.cos(e),-math.cos(a)*math.cos(e),math.sin(e)))
    lens=bpy.data.cameras.new('Study')
    lens.type='ORTHO'
    lens.ortho_scale=span*max(1.,r.resolution_x/r.resolution_y)
    lens.clip_end=150.
    camera=bpy.data.objects.new('Study',lens)
    scene.collection.objects.link(camera)
    camera.location=target+28*axis
    camera.rotation_euler=(-axis).to_track_quat('-Z','Y').to_euler()
    scene.camera=camera
    bpy.context.view_layer.update()
    return scene
if __name__=='__main__':
    blend,dst,view,*tail=sys.argv[sys.argv.index('--')+1:]
    bpy.ops.wm.open_mainfile(filepath=str(Path(blend).resolve()),load_ui=False,use_scripts=False)
    sc=studio(view,int(tail[0]) if tail else 640,int(tail[1]) if len(tail)>1 else 4)
    sc.render.filepath=str(Path(dst).resolve())
    bpy.ops.render.render(write_still=True)
