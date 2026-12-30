"""Run with Blender 4.5 in an isolated process. Camera looks down -Z, world Y is up.
All meshes, poses and camera keyframes live in the saved scene. No interactive state needed.
"""
import sys
from pathlib import Path
import json
from math import pi,sin,cos,atan2,exp,floor
import bpy
import numpy as np


def mesh(name,verts,faces,mat):
    data=bpy.data.meshes.new(name)
    data.from_pydata(verts,[],faces)
    data.update()
    obj=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    data.materials.append(mat)
    return obj


def body(name,mat):
    # A compact tapered body, beak, and two separate tail streamers. Dimensions in metres.
    rings=[(-.083,.004,.003,.001),(-.059,.013,.011,0),(-.02,.021,.022,-.003),
           (.017,.024,.021,-.002),(.047,.016,.016,.002),(.063,.014,.014,.006),
           (.076,.006,.005,.006),(.085,.0004,.0004,.004)]
    verts=[(x,y+ry*cos(j*pi/4),rz*sin(j*pi/4)) for x,ry,rz,y in rings for j in range(8)]
    faces=[(i*8+j,i*8+(j+1)%8,(i+1)*8+(j+1)%8,(i+1)*8+j) for i in range(len(rings)-1) for j in range(8)]
    for sign in [-1,1]:
        i=len(verts)
        verts.extend([(-.048,0,0),(-.056,0,.011*sign),(-.126,.009,.038*sign),(-.093,.006,0)])
        faces.append((i,i+1,i+2,i+3))
    return mesh(name,verts,faces,mat)


def wing(name,side,mat):
    # Sickle outline with a cambered leading edge and narrower outer primaries.
    rows=[(.009,.035,-.041),(.046,.044,-.039),(.085,.042,-.032),
          (.118,.026,-.036),(.146,.004,-.047),(.17,-.022,-.063),
          (.194,-.052,-.081),(.216,-.092,-.103),(.223,-.119,-.119)]
    verts=[]
    for z,front,back in rows:
        verts.extend([(front,0,z*side),(.7*front+.3*back,(front-back)*.092,z*side),(back,-.003,z*side)])
    faces=[(3*k+j,3*(k+1)+j,3*(k+1)+j+1,3*k+j+1) for k in range(len(rows)-1) for j in range(2)]
    obj=mesh(name,verts,faces,mat)
    obj.shape_key_add(name='Glide')
    fold=obj.shape_key_add(name='Wrist flex')
    for p in fold.data:
        fraction=max(0,(abs(p.co.z)-.101)/.122)
        p.co.x-=.036*fraction
        p.co.y-=.066*fraction
        p.co.z-=side*.033*fraction
    return obj,fold


def take(scene,name,birds,offset,total,last,mat):
    for i,bird in enumerate(birds):
        prefix=name+' %02d'%(i+1)
        torso=body(prefix,mat)
        wings=[wing(prefix+suffix,s,mat) for s,suffix in [(-1,' left'),(1,' right')]]
        for w,fold in wings:w.parent=torso
        for f,hidden in [(offset-1,True),(offset,False),(offset+total,True)]:
            for obj in [torso,wings[0][0],wings[1][0]]:
                for prop in ('hide_render','hide_viewport'):
                    setattr(obj,prop,hidden)
                    obj.keyframe_insert(data_path=prop,frame=f)
        depth,x0,y0,speed,climb,yaw,bank,phase=bird
        for j in range(total*2+1):
            time=j/60
            real=time*last
            t=offset+j/2
            angle=real*2.6+phase
            x=(x0-.5)*depth/1.25 + speed*real
            y=(.5-y0)*depth*(16/9)/1.25 + climb*real+.094*(sin(angle)-sin(phase))
            z=-depth-speed*yaw*real+.21*(cos(angle)-cos(phase))
            torso.location=(x,y,z)
            torso.rotation_euler=(bank+.22*cos(angle),atan2(speed*yaw+.546*sin(angle),speed),
                                  atan2(climb+.244*cos(angle),speed))
            torso.keyframe_insert(data_path='location',frame=t)
            torso.keyframe_insert(data_path='rotation_euler',frame=t)
            # Stagger bursts of two or three strokes between banks and glides.
            clock=real*2*pi*(8.75+(i%4)*.31)+phase*2
            duty=max(0,min(1,(cos(real*7.6+phase)-.17)*2.6))
            for (w,fold),side in zip(wings,[-1,1]):
                w.rotation_euler.x=-side*(.09+.55*duty*sin(clock)+.035*sin(phase+real*3))
                w.keyframe_insert(data_path='rotation_euler',frame=t)
                fold.value=max(0,duty*(.38+.55*cos(clock)))
                fold.keyframe_insert(data_path='value',frame=t)


def project(scene,job,work):
    # Cache actual evaluated Blender geometry under a 72 degree shutter. The CPU
    # compositor can rasterize just the visible silhouette without lighting the entire sky.
    coords=[]
    dg=bpy.context.evaluated_depsgraph_get()
    for shot in job['shots']:
        for j,off in enumerate(shot['track']):
            seq=[]
            for sub in np.linspace(-.10,.10,7):
                t=shot['frame']+j+sub
                if j==0 or j==len(shot['track'])-1:t=shot['frame']+j
                scene.frame_set(floor(t),subframe=float(t-floor(t)))
                camera=scene.camera.evaluated_get(dg)
                matrix=np.array(camera.calc_matrix_camera(dg,x=1080,y=1920) @ camera.matrix_world.inverted())
                birds={}
                for obj in scene.objects:
                    if obj.type!='MESH' or obj.hide_render:continue
                    e=obj.evaluated_get(dg)
                    v=np.empty(len(e.data.vertices)*3,dtype=np.float32)
                    e.data.vertices.foreach_get('co',v)
                    v=v.reshape(-1,3)
                    p=np.c_[v,np.ones(len(v))]@(matrix@np.array(e.matrix_world)).T
                    xy=(p[:,:2]/p[:,3:4]*[.5,-.5]+.5)*[1080,1920]
                    if xy[:,0].max()<-8 or xy[:,0].min()>1088:continue
                    name=(obj.parent or obj).name
                    data=birds.setdefault(name,dict(depth=round(float(p[:,3].mean()),3),polygons=[]))
                    if obj.parent:
                        outline=[*range(0,len(xy),3),*range(len(xy)-1,0,-3)]
                        data['polygons'].append(xy[outline].round(2).tolist())
                    else:
                        data['polygons'].extend([xy[:64].round(2).tolist(),xy[64:68].round(2).tolist(),xy[68:].round(2).tolist()])
                seq.append(list(birds.values()))
            coords.append(seq)
    (work/'projected.json').write_text(json.dumps(coords,separators=(',',':')))


def main(work):
    job=json.loads((work/'camera.json').read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name='Flight | coastal passage'
    scene.render.engine='CYCLES'
    scene.cycles.device='CPU'
    scene.cycles.samples=4
    scene.cycles.use_denoising=False
    scene.render.threads_mode='FIXED'
    scene.render.threads=1
    scene.render.fps=30
    scene.render.resolution_percentage=100
    scene.render.resolution_x=1080
    scene.render.resolution_y=1920
    scene.render.film_transparent=True
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.view_settings.view_transform='Standard'
    scene.render.filepath='//Render/Swift-'
    mat=bpy.data.materials.new('Distant slate')
    mat.use_nodes=True
    mat.diffuse_color=(.023,.032,.047,1.)
    tree=mat.node_tree
    emit=tree.nodes.new('ShaderNodeEmission')
    emit.inputs['Color'].default_value=mat.diffuse_color
    tree.links.new(emit.outputs[0],tree.nodes.get('Material Output').inputs['Surface'])
    cam=bpy.data.cameras.new('Tracked 45mm')
    cam.lens=45
    cam.sensor_width=36
    cam.sensor_fit='HORIZONTAL'
    rig=bpy.data.objects.new('Camera | background motion',cam)
    bpy.context.collection.objects.link(rig)
    scene.camera=rig
    scene.frame_start=1
    scene.frame_end=sum(len(s['track']) for s in job['shots'])
    for s in job['shots']:
        scene.timeline_markers.new(s['name'],frame=s['frame'])
        for i,(x,y) in enumerate(s['track']):
            cam.shift_x=-x/1080
            cam.shift_y=y/1080
            for prop in ('shift_x','shift_y'):cam.keyframe_insert(data_path=prop,frame=i+s['frame'])
    for t in job['groups']:
        take(scene,t['name'],t['birds'],t['frame'],t['length'],t['speed'],mat)
    scene.frame_set(12)
    bpy.ops.wm.save_as_mainfile(filepath=str(work/'Flight.blend'),compress=True)
    project(scene,job,work)
    print('Flight frames',scene.frame_end,flush=True)

if __name__=='__main__':main(Path(sys.argv[sys.argv.index('--')+1]).resolve())
