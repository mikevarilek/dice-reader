"""Camera-like scene choices informed by the available d6 development photos.

The meshes and assigned results still use the Studio contract. These are
procedural approximations of patterns, not reconstructions of particular shots.
"""
import math


def surface(m,rig,vector,tint,strength):
    def noise(size,detail=1.8):
        return m.noise(size,detail,.11,vector)

    def warp(amount,scale):
        grain=m.nodes.new("ShaderNodeTexNoise")
        grain.inputs["Scale"].default_value=scale
        grain.inputs["Detail"].default_value=1.9
        m.link(vector,grain.inputs["Vector"])
        bend=m.nodes.new("ShaderNodeVectorMath")
        bend.operation="SCALE"
        m.link(grain.outputs["Color"],bend.inputs["Vector"])
        bend.inputs["Scale"].default_value=amount
        total=m.nodes.new("ShaderNodeVectorMath")
        total.operation="ADD"
        m.link(vector,total.inputs[0])
        m.link(bend.outputs[0],total.inputs[1])
        return total.outputs[0]

    if rig=="emboss":
        # Raised leather-grain blocks, each roughly 1/12 of a cube face.
        pos=warp(1.83,.15)
        cells=m.nodes.new("ShaderNodeTexVoronoi")
        cells.voronoi_dimensions="2D"
        cells.feature="DISTANCE_TO_EDGE"
        cells.inputs["Scale"].default_value=1.
        cells.inputs["Randomness"].default_value=.335
        m.link(pos,cells.inputs["Vector"])
        dist=cells.outputs["Distance"]
        color=m.curve(dist,[(.005,"0f080a"),(.075,"1a0f13"),(.224,tint),(.468,"3a292c")])
        height=m.curve(dist,[(.001,"151515"),(.112,"909090"),(.228,"d2d2d2"),(.45,"f3f3f3")])
        grain=noise(7.1)
        m.shader("Roughness",m.remap(grain,.21,.46))
        m.bump(m.mix(height,grain,.107,"ADD"),strength,.032)
    elif rig=="knit":
        # Alternating over-under fibres, with small warp imperfections.
        pos=warp(.75,.081)
        checker=m.nodes.new("ShaderNodeTexChecker")
        checker.inputs["Scale"].default_value=1.
        m.link(pos,checker.inputs["Vector"])
        def yarn(axis):
            wave=m.nodes.new("ShaderNodeTexWave")
            wave.wave_type="BANDS"
            wave.bands_direction=axis
            wave.inputs["Scale"].default_value=math.tau/20.
            wave.inputs["Phase Offset"].default_value=-math.pi/2
            m.link(pos,wave.inputs["Vector"])
            return wave.outputs["Fac"]
        height=m.mix(yarn("X"),yarn("Y"),checker.outputs["Fac"])
        grain=noise(2.62)
        color=m.curve(height,[(.01,"040407"),(.64,"101016"),(.97,"37373c")])
        color=m.mix(color,grain,.37,"MULTIPLY")
        m.bump(m.mix(height,grain,.16,"ADD"),strength,.021)
    else:
        # Light fibres against a black field, with an independent coarse warp.
        grain=noise(.98,1.2)
        color=m.curve(grain,[(.365,"040408"),(.558,"08080b"),(.635,"434148"),(.706,"b5aab4")])
        h=m.mix(noise(.16),grain,.67)
        m.bump(h,strength,.026)
    m.shader("Base Color",color)
    m.shader("Specular IOR Level",.31 if rig=="emboss" else .176)
    return m.mat


def reading_view(rng,sides,style):
    """Tilt, desired footprint, focus offset and effective aperture diameter."""
    if sides==4:
        tilt=rng.uniform(.01,.149)
    elif sides==6:
        if style=="sunbeam":
            tilt=rng.uniform(.24,.48)
        elif rng.random()<.82:
            tilt=rng.uniform(.008,.129)
        else:
            tilt=rng.uniform(.127,.323)
    else:
        tilt=rng.triangular(.01,.374,.083)
    fraction=rng.triangular(.43,.74,.55)
    aperture=rng.uniform(.21,.66)
    offset=rng.uniform(-.71,2.38)
    if sides==6:
        aperture*=1.27
        offset=1+(offset-1)*1.18
    return tilt,fraction,offset,aperture


def lamps(rng,angle,warm,cool):
    """Window or nearby task lamp, lower ambient level and occasional glare."""
    rim=(8.,angle+2.48,6.,1.52,3.4,rng.uniform(28,74),warm)
    fill=(6.,angle-1.72,8.,5.,6.,rng.uniform(36,68),"fff5ee")
    if rng.random()<.35:
        key=(6.1,angle,9.6,6.7,4.8,rng.uniform(382,567),cool)
    else:
        key=(4.6,angle,8.8,3.2,2.7,rng.uniform(332,463),cool)
    return [key,rim,fill],rng.uniform(.08,.166)
