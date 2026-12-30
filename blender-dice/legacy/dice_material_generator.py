"""
Blender Dice Material Generator
Creates realistic dice materials with various plastic types, damage effects, 
and special visual effects (galaxy, gradients, swirls, etc.)
"""

import bpy
import math
from mathutils import Vector, Color
import random


class DiceMaterialGenerator:
    """Generator for creating realistic dice materials with various effects."""
    
    def __init__(self, report_func=None):
        """
        Initialize the material generator.
        
        Args:
            report_func: Optional function to report messages (for UI feedback)
        """
        self.report_func = report_func
    
    def _report(self, message, type='INFO'):
        """Report a message using the provided report function or print."""
        if self.report_func:
            try:
                self.report_func({type}, message)
            except Exception as e:
                print(f"[{type}] {message} (report error: {e})")
        else:
            print(f"[{type}] {message}")
    
    def clear_material(self, obj):
        """Clear all materials from an object."""
        obj.data.materials.clear()
    
    def create_material(self, name, material_type, color, **kwargs):
        """
        Create a material with specified type and parameters.
        
        Args:
            name: Material name
            material_type: Type of material (e.g., 'abs', 'acrylic', 'transparent')
            color: Base color (RGB or RGBA tuple)
            **kwargs: Additional parameters for material customization
        
        Returns:
            Created material object
        """
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Clear default nodes
        nodes.clear()
        
        # Get material creation function
        material_funcs = {
            'abs': self._create_abs_material,
            'acrylic': self._create_acrylic_material,
            'transparent': self._create_transparent_material,
            'translucent': self._create_translucent_material,
            'frosted': self._create_frosted_material,
        }
        
        # Create base material
        if material_type in material_funcs:
            output_node = material_funcs[material_type](mat, color, **kwargs)
        else:
            output_node = self._create_abs_material(mat, color, **kwargs)
        
        # Add special effects if requested
        if kwargs.get('galaxy_effect'):
            output_node = self._add_galaxy_effect(mat, output_node, **kwargs)
        
        if kwargs.get('gradient_effect'):
            output_node = self._add_gradient_effect(mat, output_node, **kwargs)
        
        if kwargs.get('swirl_effect'):
            output_node = self._add_swirl_effect(mat, output_node, **kwargs)
        
        if kwargs.get('cloudy_effect'):
            output_node = self._add_cloudy_effect(mat, output_node, **kwargs)
        
        # Add damage effects if requested
        if kwargs.get('damage_level', 0) > 0:
            output_node = self._add_damage_effects(mat, output_node, **kwargs)
        
        # Add edge rounding if requested
        if kwargs.get('rounded_edges', False):
            self._add_rounded_edges(mat, output_node, **kwargs)
        
        return mat
    
    def _create_abs_material(self, mat, color, **kwargs):
        """Create standard ABS plastic material (matte finish)."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Create output node
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (400, 0)
        
        # Create Principled BSDF
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (0, 0)
        
        # Set ABS properties
        if len(color) >= 3:
            bsdf.inputs['Base Color'].default_value = (*color[:3], 1.0) if len(color) == 3 else color[:4]
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Roughness'].default_value = kwargs.get('roughness', 0.5)
        bsdf.inputs['Specular IOR Level'].default_value = 0.5
        
        # Connect
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        
        return bsdf
    
    def _create_acrylic_material(self, mat, color, **kwargs):
        """Create glossy acrylic material."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (400, 0)
        
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (0, 0)
        
        # Glossy acrylic properties
        if len(color) >= 3:
            bsdf.inputs['Base Color'].default_value = (*color[:3], 1.0) if len(color) == 3 else color[:4]
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Roughness'].default_value = kwargs.get('roughness', 0.1)  # Very smooth
        bsdf.inputs['Specular IOR Level'].default_value = 0.8
        bsdf.inputs['Coat Weight'].default_value = 0.3  # Add clear coat
        bsdf.inputs['Coat Roughness'].default_value = 0.05
        
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        
        return bsdf
    
    def _create_transparent_material(self, mat, color, **kwargs):
        """Create transparent/clear acrylic material."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Enable transparency (with version compatibility)
        # Blender 4.2+ uses different attributes
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
        if hasattr(mat, 'shadow_method'):
            mat.shadow_method = 'HASHED'
        # Note: In Blender 4.2+, shadow_method moved to object.visible_shadow
        
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (600, 0)
        
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        # Transparent properties
        if len(color) >= 3:
            bsdf.inputs['Base Color'].default_value = (*color[:3], 1.0) if len(color) == 3 else color[:4]
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Roughness'].default_value = kwargs.get('roughness', 0.05)
        bsdf.inputs['IOR'].default_value = kwargs.get('ior', 1.49)  # Acrylic IOR
        bsdf.inputs['Transmission Weight'].default_value = kwargs.get('transparency', 0.95)
        bsdf.inputs['Alpha'].default_value = kwargs.get('alpha', 1.0)
        
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        
        return bsdf
    
    def _create_translucent_material(self, mat, color, **kwargs):
        """Create translucent material with subsurface scattering."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Enable transparency (with version compatibility)
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
        
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (600, 0)
        
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        # Translucent properties
        if len(color) >= 3:
            bsdf.inputs['Base Color'].default_value = (*color[:3], 1.0) if len(color) == 3 else color[:4]
            # Subsurface Color may not exist in newer Blender versions
            if 'Subsurface Color' in bsdf.inputs:
                bsdf.inputs['Subsurface Color'].default_value = (*color[:3], 1.0) if len(color) == 3 else color[:4]
        
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Roughness'].default_value = kwargs.get('roughness', 0.2)
        bsdf.inputs['Subsurface Weight'].default_value = kwargs.get('subsurface', 0.5)
        bsdf.inputs['Subsurface Radius'].default_value = (1.0, 1.0, 1.0)
        bsdf.inputs['Transmission Weight'].default_value = kwargs.get('transparency', 0.5)
        bsdf.inputs['IOR'].default_value = kwargs.get('ior', 1.45)
        
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        
        return bsdf
    
    def _create_frosted_material(self, mat, color, **kwargs):
        """Create frosted/matte transparent material."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Enable transparency (with version compatibility)
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
        
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (600, 0)
        
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (200, 0)
        
        # Frosted properties
        if len(color) >= 3:
            bsdf.inputs['Base Color'].default_value = (*color[:3], 1.0) if len(color) == 3 else color[:4]
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Roughness'].default_value = kwargs.get('roughness', 0.4)  # More rough
        bsdf.inputs['IOR'].default_value = 1.45
        bsdf.inputs['Transmission Weight'].default_value = kwargs.get('transparency', 0.7)
        
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        
        return bsdf
    
    def _add_galaxy_effect(self, mat, base_node, **kwargs):
        """Add galaxy/glitter effect with small dots."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Texture coordinate
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-1200, -300)
        
        # Create voronoi texture for dots - use F1 distance for clear dots
        voronoi = nodes.new(type='ShaderNodeTexVoronoi')
        voronoi.location = (-1000, -300)
        voronoi.feature = 'F1'  # Changed from DISTANCE_TO_EDGE for better dots
        voronoi.voronoi_dimensions = '3D'
        voronoi.inputs['Scale'].default_value = kwargs.get('galaxy_scale', 100.0)
        voronoi.inputs['Randomness'].default_value = 1.0
        
        links.new(tex_coord.outputs['Object'], voronoi.inputs['Vector'])
        
        # Invert the voronoi output to get bright dots on dark background
        invert = nodes.new(type='ShaderNodeInvert')
        invert.location = (-800, -300)
        links.new(voronoi.outputs['Distance'], invert.inputs['Color'])
        
        # Color ramp to create sharp dots
        color_ramp = nodes.new(type='ShaderNodeValToRGB')
        color_ramp.location = (-600, -300)
        # Adjusted for more visible dots - lower density value = more dots
        density = kwargs.get('galaxy_density', 0.95)
        color_ramp.color_ramp.elements[0].position = 0.0
        color_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        color_ramp.color_ramp.elements[1].position = 1.0 - density  # Inverted logic
        color_ramp.color_ramp.elements[1].color = (0, 0, 0, 1)
        
        # Add a third element for the bright dots
        if len(color_ramp.color_ramp.elements) < 3:
            color_ramp.color_ramp.elements.new(1.0)
        color_ramp.color_ramp.elements[2].position = 1.0
        
        # Galaxy color
        galaxy_color = kwargs.get('galaxy_color', (1.0, 0.8, 0.3, 1.0))
        color_ramp.color_ramp.elements[2].color = galaxy_color
        
        links.new(invert.outputs['Color'], color_ramp.inputs['Fac'])
        
        # Store current base color connection if any
        current_base_color = None
        if base_node.inputs['Base Color'].links:
            current_base_color = base_node.inputs['Base Color'].links[0].from_socket
            # Disconnect it
            links.remove(base_node.inputs['Base Color'].links[0])
        else:
            # Store the default value
            current_base_color = base_node.inputs['Base Color'].default_value
        
        # Use the particle pattern as a MASK
        # Convert color to brightness value
        rgb_to_bw = nodes.new(type='ShaderNodeRGBToBW')
        rgb_to_bw.location = (-500, -200)
        links.new(color_ramp.outputs['Color'], rgb_to_bw.inputs['Color'])
        
        # Scale galaxy color by mask (only bright where particles are)
        multiply_galaxy = nodes.new(type='ShaderNodeMix')
        multiply_galaxy.data_type = 'RGBA'
        multiply_galaxy.location = (-400, -200)
        multiply_galaxy.blend_type = 'MULTIPLY'
        multiply_galaxy.inputs['Factor'].default_value = 1.0
        
        links.new(rgb_to_bw.outputs['Val'], multiply_galaxy.inputs['A'])
        links.new(color_ramp.outputs['Color'], multiply_galaxy.inputs['B'])
        
        # Scale by intensity
        intensity_scale = nodes.new(type='ShaderNodeMix')
        intensity_scale.data_type = 'RGBA'
        intensity_scale.location = (-300, -200)
        intensity_scale.blend_type = 'MULTIPLY'
        intensity_scale.inputs['Factor'].default_value = 1.0
        intensity_scale.inputs['A'].default_value = (
            kwargs.get('galaxy_intensity', 0.3),
            kwargs.get('galaxy_intensity', 0.3),
            kwargs.get('galaxy_intensity', 0.3),
            1.0
        )
        links.new(multiply_galaxy.outputs['Result'], intensity_scale.inputs['B'])
        
        # ADD galaxy sparkles to base color (pure addition)
        add_colors = nodes.new(type='ShaderNodeMix')
        add_colors.data_type = 'RGBA'
        add_colors.location = (-100, -100)
        add_colors.blend_type = 'ADD'
        add_colors.inputs['Factor'].default_value = 1.0
        
        # A = base color (unchanged), B = scaled galaxy particles (added on top)
        if hasattr(current_base_color, 'node'):
            links.new(current_base_color, add_colors.inputs['A'])
        else:
            add_colors.inputs['A'].default_value = tuple(current_base_color)
        
        links.new(intensity_scale.outputs['Result'], add_colors.inputs['B'])
        
        # Connect result to base color
        links.new(add_colors.outputs['Result'], base_node.inputs['Base Color'])
        
        # Add emission for sparkle
        if kwargs.get('galaxy_emission', True):
            emission = nodes.new(type='ShaderNodeEmission')
            emission.location = (-200, -400)
            emission.inputs['Strength'].default_value = kwargs.get('galaxy_emission_strength', 2.0)  # Increased for visibility
            
            links.new(color_ramp.outputs['Color'], emission.inputs['Color'])
            
            # Mix emission with base shader
            add_shader = nodes.new(type='ShaderNodeAddShader')
            add_shader.location = (200, -200)
            
            output = [n for n in nodes if n.type == 'OUTPUT_MATERIAL'][0]
            
            # Disconnect base shader from output
            for link in output.inputs['Surface'].links:
                links.remove(link)
            
            links.new(base_node.outputs['BSDF'], add_shader.inputs[0])
            links.new(emission.outputs['Emission'], add_shader.inputs[1])
            links.new(add_shader.outputs['Shader'], output.inputs['Surface'])
        
        return base_node
    
    def _add_gradient_effect(self, mat, base_node, **kwargs):
        """Add gradient color effect."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Get gradient parameters
        gradient_type = kwargs.get('gradient_type', 'linear')  # linear, radial, spherical
        gradient_color1 = kwargs.get('gradient_color1', (1.0, 0.0, 0.0, 1.0))
        gradient_color2 = kwargs.get('gradient_color2', (0.0, 0.0, 1.0, 1.0))
        
        # Ensure colors are RGBA tuples
        if len(gradient_color1) == 3:
            gradient_color1 = (*gradient_color1, 1.0)
        if len(gradient_color2) == 3:
            gradient_color2 = (*gradient_color2, 1.0)
        
        # Texture coordinate
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-1200, -600)
        
        # Separate XYZ to use Z coordinate for vertical gradient
        separate_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
        separate_xyz.location = (-1000, -600)
        
        # Mapping for control and positioning
        mapping = nodes.new(type='ShaderNodeMapping')
        mapping.location = (-1100, -600)
        mapping.inputs['Location'].default_value = kwargs.get('gradient_location', (0, 0, 0))
        mapping.inputs['Rotation'].default_value = kwargs.get('gradient_rotation', (0, 0, 0))
        mapping.inputs['Scale'].default_value = kwargs.get('gradient_scale', (1, 1, 1))
        
        links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
        links.new(mapping.outputs['Vector'], separate_xyz.inputs['Vector'])
        
        # Use gradient type
        if gradient_type == 'radial':
            # For radial, use distance from center
            vector_math = nodes.new(type='ShaderNodeVectorMath')
            vector_math.location = (-900, -600)
            vector_math.operation = 'LENGTH'
            links.new(mapping.outputs['Vector'], vector_math.inputs[0])
            gradient_output = vector_math.outputs['Value']
        elif gradient_type == 'spherical':
            # For spherical, same as radial
            vector_math = nodes.new(type='ShaderNodeVectorMath')
            vector_math.location = (-900, -600)
            vector_math.operation = 'LENGTH'
            links.new(mapping.outputs['Vector'], vector_math.inputs[0])
            gradient_output = vector_math.outputs['Value']
        else:
            # Linear gradient uses Z coordinate (vertical)
            gradient_output = separate_xyz.outputs['Z']
        
        # Map to 0-1 range using ColorRamp
        range_ramp = nodes.new(type='ShaderNodeValToRGB')
        range_ramp.location = (-800, -600)
        range_ramp.color_ramp.elements[0].position = 0.0
        range_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        range_ramp.color_ramp.elements[1].position = 1.0
        range_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        
        links.new(gradient_output, range_ramp.inputs['Fac'])
        
        # Color ramp for gradient colors - set positions explicitly
        color_ramp = nodes.new(type='ShaderNodeValToRGB')
        color_ramp.location = (-600, -600)
        color_ramp.color_ramp.interpolation = 'LINEAR'
        color_ramp.color_ramp.elements[0].position = 0.0
        color_ramp.color_ramp.elements[0].color = gradient_color1
        color_ramp.color_ramp.elements[1].position = 1.0
        color_ramp.color_ramp.elements[1].color = gradient_color2
        
        links.new(range_ramp.outputs['Color'], color_ramp.inputs['Fac'])
        
        # Store current base color connection if any
        current_base_color = None
        if base_node.inputs['Base Color'].links:
            current_base_color = base_node.inputs['Base Color'].links[0].from_socket
            # Disconnect it
            links.remove(base_node.inputs['Base Color'].links[0])
        else:
            # Store the default value
            current_base_color = base_node.inputs['Base Color'].default_value
        
        # Mix with existing color - use MIX blend for proper gradient
        mix = nodes.new(type='ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.location = (-400, -400)
        mix.blend_type = 'MIX'  # Standard mixing for gradient
        mix.inputs['Factor'].default_value = kwargs.get('gradient_intensity', 1.0)
        
        # For gradient, we want to replace the color, so gradient goes to A
        links.new(color_ramp.outputs['Color'], mix.inputs['A'])
        
        # Connect previous color to B
        # Check if it's a socket (has 'node' attribute) or a default value
        if hasattr(current_base_color, 'node'):
            # It was a socket connection
            links.new(current_base_color, mix.inputs['B'])
        else:
            # It was a default value (tuple, list, or bpy_prop_array)
            mix.inputs['B'].default_value = tuple(current_base_color)
        
        # Connect mix result to base color
        links.new(mix.outputs['Result'], base_node.inputs['Base Color'])
        
        return base_node
    
    def _add_swirl_effect(self, mat, base_node, **kwargs):
        """Add swirled/marbled multi-color pattern."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Texture coordinate
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-1200, -900)
        
        # Wave texture for swirl pattern
        wave = nodes.new(type='ShaderNodeTexWave')
        wave.location = (-1000, -900)
        wave.wave_type = 'RINGS'
        wave.rings_direction = 'SPHERICAL'
        wave.inputs['Scale'].default_value = kwargs.get('swirl_scale', 5.0)
        wave.inputs['Distortion'].default_value = kwargs.get('swirl_distortion', 10.0)
        wave.inputs['Detail'].default_value = kwargs.get('swirl_detail', 4.0)
        
        links.new(tex_coord.outputs['Object'], wave.inputs['Vector'])
        
        # Noise texture for variation
        noise = nodes.new(type='ShaderNodeTexNoise')
        noise.location = (-1000, -1100)
        noise.inputs['Scale'].default_value = kwargs.get('swirl_noise_scale', 3.0)
        noise.inputs['Detail'].default_value = 4.0
        
        links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
        
        # Mix wave and noise
        mix_tex = nodes.new(type='ShaderNodeMix')
        mix_tex.data_type = 'FLOAT'
        mix_tex.location = (-800, -1000)
        mix_tex.inputs['Factor'].default_value = 0.5
        
        links.new(wave.outputs['Fac'], mix_tex.inputs['A'])
        links.new(noise.outputs['Fac'], mix_tex.inputs['B'])
        
        # Color ramp for swirl colors
        color_ramp = nodes.new(type='ShaderNodeValToRGB')
        color_ramp.location = (-600, -900)
        
        # Add multiple color stops for swirl
        swirl_colors = kwargs.get('swirl_colors', [
            (0.0, (1.0, 0.0, 0.5, 1.0)),
            (0.5, (0.5, 0.0, 1.0, 1.0)),
            (1.0, (0.0, 0.5, 1.0, 1.0))
        ])
        
        # Clear existing elements
        while len(color_ramp.color_ramp.elements) > 2:
            color_ramp.color_ramp.elements.remove(color_ramp.color_ramp.elements[0])
        
        # Set first two
        if len(swirl_colors) >= 2:
            color_ramp.color_ramp.elements[0].position = swirl_colors[0][0]
            color_ramp.color_ramp.elements[0].color = swirl_colors[0][1]
            color_ramp.color_ramp.elements[1].position = swirl_colors[1][0]
            color_ramp.color_ramp.elements[1].color = swirl_colors[1][1]
        
        # Add additional colors
        for i in range(2, len(swirl_colors)):
            new_element = color_ramp.color_ramp.elements.new(swirl_colors[i][0])
            new_element.color = swirl_colors[i][1]
        
        links.new(mix_tex.outputs['Result'], color_ramp.inputs['Fac'])
        
        # Store current base color connection if any
        current_base_color = None
        if base_node.inputs['Base Color'].links:
            current_base_color = base_node.inputs['Base Color'].links[0].from_socket
            # Disconnect it
            links.remove(base_node.inputs['Base Color'].links[0])
        else:
            # Store the default value
            current_base_color = base_node.inputs['Base Color'].default_value
        
        # For swirls, we want the pattern to modulate between colors
        # Use swirl intensity as control
        intensity_factor = nodes.new(type='ShaderNodeMath')
        intensity_factor.location = (-500, -800)
        intensity_factor.operation = 'MULTIPLY'
        intensity_factor.inputs[1].default_value = kwargs.get('swirl_intensity', 0.8)
        links.new(mix_tex.outputs['Result'], intensity_factor.inputs[0])
        
        # Mix base color with swirl pattern
        mix = nodes.new(type='ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.location = (-200, -700)
        mix.blend_type = 'MIX'
        
        # Use pattern intensity as factor
        links.new(intensity_factor.outputs['Value'], mix.inputs['Factor'])
        
        # A = base color, B = swirl colors
        if hasattr(current_base_color, 'node'):
            links.new(current_base_color, mix.inputs['A'])
        else:
            mix.inputs['A'].default_value = tuple(current_base_color)
        
        links.new(color_ramp.outputs['Color'], mix.inputs['B'])
        
        # Connect mix result to base color
        links.new(mix.outputs['Result'], base_node.inputs['Base Color'])
        
        return base_node
    
    def _add_cloudy_effect(self, mat, base_node, **kwargs):
        """Add cloudy/volumetric pattern."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        # Texture coordinate
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-1000, -1300)
        
        # Noise texture for clouds
        noise = nodes.new(type='ShaderNodeTexNoise')
        noise.location = (-800, -1300)
        noise.inputs['Scale'].default_value = kwargs.get('cloud_scale', 4.0)
        noise.inputs['Detail'].default_value = kwargs.get('cloud_detail', 6.0)
        noise.inputs['Roughness'].default_value = kwargs.get('cloud_roughness', 0.6)
        
        links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
        
        # Color ramp for cloud definition
        color_ramp = nodes.new(type='ShaderNodeValToRGB')
        color_ramp.location = (-600, -1300)
        
        cloud_color = kwargs.get('cloud_color', (1.0, 1.0, 1.0, 1.0))
        cloud_contrast = kwargs.get('cloud_contrast', 0.5)
        
        color_ramp.color_ramp.elements[0].position = cloud_contrast
        color_ramp.color_ramp.elements[0].color = (0, 0, 0, 0)
        color_ramp.color_ramp.elements[1].position = cloud_contrast + 0.3
        color_ramp.color_ramp.elements[1].color = cloud_color
        
        links.new(noise.outputs['Fac'], color_ramp.inputs['Fac'])
        
        # Store current base color connection if any
        current_base_color = None
        if base_node.inputs['Base Color'].links:
            current_base_color = base_node.inputs['Base Color'].links[0].from_socket
            # Disconnect it
            links.remove(base_node.inputs['Base Color'].links[0])
        else:
            # Store the default value
            current_base_color = base_node.inputs['Base Color'].default_value
        
        # Extract cloud pattern brightness as mask
        cloud_to_bw = nodes.new(type='ShaderNodeRGBToBW')
        cloud_to_bw.location = (-500, -1200)
        links.new(color_ramp.outputs['Color'], cloud_to_bw.inputs['Color'])
        
        # Scale cloud color by mask (only bright where clouds are)
        multiply_cloud = nodes.new(type='ShaderNodeMix')
        multiply_cloud.data_type = 'RGBA'
        multiply_cloud.location = (-400, -1200)
        multiply_cloud.blend_type = 'MULTIPLY'
        multiply_cloud.inputs['Factor'].default_value = 1.0
        
        links.new(cloud_to_bw.outputs['Val'], multiply_cloud.inputs['A'])
        links.new(color_ramp.outputs['Color'], multiply_cloud.inputs['B'])
        
        # Scale by intensity
        cloud_intensity_scale = nodes.new(type='ShaderNodeMix')
        cloud_intensity_scale.data_type = 'RGBA'
        cloud_intensity_scale.location = (-300, -1200)
        cloud_intensity_scale.blend_type = 'MULTIPLY'
        cloud_intensity_scale.inputs['Factor'].default_value = 1.0
        cloud_intensity_scale.inputs['A'].default_value = (
            kwargs.get('cloud_intensity', 0.3),
            kwargs.get('cloud_intensity', 0.3),
            kwargs.get('cloud_intensity', 0.3),
            1.0
        )
        links.new(multiply_cloud.outputs['Result'], cloud_intensity_scale.inputs['B'])
        
        # ADD clouds to base color (pure addition)
        add_clouds = nodes.new(type='ShaderNodeMix')
        add_clouds.data_type = 'RGBA'
        add_clouds.location = (-100, -1100)
        add_clouds.blend_type = 'ADD'
        add_clouds.inputs['Factor'].default_value = 1.0
        
        # A = base color (unchanged), B = scaled clouds (added on top)
        if hasattr(current_base_color, 'node'):
            links.new(current_base_color, add_clouds.inputs['A'])
        else:
            add_clouds.inputs['A'].default_value = tuple(current_base_color)
        
        links.new(cloud_intensity_scale.outputs['Result'], add_clouds.inputs['B'])
        
        # Connect result to base color
        links.new(add_clouds.outputs['Result'], base_node.inputs['Base Color'])
        
        return base_node
    
    def _add_damage_effects(self, mat, base_node, **kwargs):
        """Add realistic surface damage effects (chips, scratches, wear)."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        damage_level = kwargs.get('damage_level', 0.5)
        edge_wear = kwargs.get('edge_wear', True)
        
        # Texture coordinate
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-1600, -1600)
        
        # === CHIPS AND DENTS (using Voronoi for realistic damage) ===
        voronoi_chips = nodes.new(type='ShaderNodeTexVoronoi')
        voronoi_chips.location = (-1400, -1600)
        voronoi_chips.feature = 'F1'
        voronoi_chips.voronoi_dimensions = '3D'
        voronoi_chips.inputs['Scale'].default_value = 15.0 + (damage_level * 20.0)  # More chips with more damage
        
        links.new(tex_coord.outputs['Object'], voronoi_chips.inputs['Vector'])
        
        # Color ramp to create chip areas
        chip_ramp = nodes.new(type='ShaderNodeValToRGB')
        chip_ramp.location = (-1200, -1600)
        chip_ramp.color_ramp.interpolation = 'EASE'  # Smooth falloff
        # Fewer chips at low damage
        chip_threshold = 0.85 - (damage_level * 0.3)
        chip_ramp.color_ramp.elements[0].position = chip_threshold
        chip_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        chip_ramp.color_ramp.elements[1].position = chip_threshold + 0.1
        chip_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        
        links.new(voronoi_chips.outputs['Distance'], chip_ramp.inputs['Fac'])
        
        # === FINE SCRATCHES ===
        noise_scratches = nodes.new(type='ShaderNodeTexNoise')
        noise_scratches.location = (-1400, -1900)
        noise_scratches.inputs['Scale'].default_value = 80.0
        noise_scratches.inputs['Detail'].default_value = 15.0
        noise_scratches.inputs['Roughness'].default_value = 0.7
        
        links.new(tex_coord.outputs['Object'], noise_scratches.inputs['Vector'])
        
        # Scratch directionality
        scratch_ramp = nodes.new(type='ShaderNodeValToRGB')
        scratch_ramp.location = (-1200, -1900)
        scratch_ramp.color_ramp.elements[0].position = 0.4
        scratch_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        scratch_ramp.color_ramp.elements[1].position = 0.6
        scratch_ramp.color_ramp.elements[1].color = (0.3, 0.3, 0.3, 1)
        
        links.new(noise_scratches.outputs['Fac'], scratch_ramp.inputs['Fac'])
        
        # === EDGE WEAR (enhanced) ===
        edge_damage = None
        if edge_wear:
            # Geometry node for edge detection
            geometry = nodes.new(type='ShaderNodeNewGeometry')
            geometry.location = (-1600, -2200)
            
            # Color ramp to isolate and emphasize edges
            edge_ramp = nodes.new(type='ShaderNodeValToRGB')
            edge_ramp.location = (-1400, -2200)
            edge_ramp.color_ramp.interpolation = 'EASE'
            edge_ramp.color_ramp.elements[0].position = 0.4  # More sensitive
            edge_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
            edge_ramp.color_ramp.elements[1].position = 0.8
            edge_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
            
            links.new(geometry.outputs['Pointiness'], edge_ramp.inputs['Fac'])
            
            # Combine edge wear with chips for concentrated damage
            edge_chip_mix = nodes.new(type='ShaderNodeMath')
            edge_chip_mix.location = (-1200, -2200)
            edge_chip_mix.operation = 'MULTIPLY'
            edge_chip_mix.inputs[1].default_value = damage_level * 2.0
            
            links.new(edge_ramp.outputs['Color'], edge_chip_mix.inputs[0])
            edge_damage = edge_chip_mix
        
        # === COMBINE ALL DAMAGE ===
        # Add chips and scratches
        damage_add1 = nodes.new(type='ShaderNodeMath')
        damage_add1.location = (-1000, -1700)
        damage_add1.operation = 'ADD'
        
        links.new(chip_ramp.outputs['Color'], damage_add1.inputs[0])
        links.new(scratch_ramp.outputs['Color'], damage_add1.inputs[1])
        
        # Add edge wear if enabled
        if edge_wear and edge_damage:
            damage_add2 = nodes.new(type='ShaderNodeMath')
            damage_add2.location = (-800, -1800)
            damage_add2.operation = 'ADD'
            
            links.new(damage_add1.outputs['Value'], damage_add2.inputs[0])
            links.new(edge_damage.outputs['Value'], damage_add2.inputs[1])
            combined_damage = damage_add2
        else:
            combined_damage = damage_add1
        
        # Scale damage by damage level
        damage_scale = nodes.new(type='ShaderNodeMath')
        damage_scale.location = (-600, -1800)
        damage_scale.operation = 'MULTIPLY'
        damage_scale.inputs[1].default_value = damage_level
        
        links.new(combined_damage.outputs['Value'], damage_scale.inputs[0])
        
        # === BUMP/DISPLACEMENT ===
        bump = nodes.new(type='ShaderNodeBump')
        bump.location = (-400, -1800)
        bump.inputs['Strength'].default_value = 0.5 * damage_level  # Increased strength
        bump.inputs['Distance'].default_value = 0.05  # Shallower but more visible
        
        links.new(damage_scale.outputs['Value'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], base_node.inputs['Normal'])
        
        # === COLOR VARIATION (worn areas are lighter/different color) ===
        # Create a slight color shift for damaged areas
        damage_color_mix = nodes.new(type='ShaderNodeMix')
        damage_color_mix.data_type = 'RGBA'
        damage_color_mix.location = (-400, -1400)
        
        # Store current base color
        current_base_color = None
        if base_node.inputs['Base Color'].links:
            current_base_color = base_node.inputs['Base Color'].links[0].from_socket
            links.remove(base_node.inputs['Base Color'].links[0])
        else:
            current_base_color = base_node.inputs['Base Color'].default_value
        
        # Connect damage as factor
        links.new(damage_scale.outputs['Value'], damage_color_mix.inputs['Factor'])
        
        # Original color to B
        if hasattr(current_base_color, 'node'):
            links.new(current_base_color, damage_color_mix.inputs['B'])
        else:
            damage_color_mix.inputs['B'].default_value = tuple(current_base_color)
        
        # Lightened/worn color to A (make damaged areas slightly lighter)
        if hasattr(current_base_color, 'node'):
            # If there's a socket connection, we need to lighten it
            lighten = nodes.new(type='ShaderNodeMix')
            lighten.data_type = 'RGBA'
            lighten.location = (-600, -1400)
            lighten.inputs['Factor'].default_value = 0.3
            lighten.inputs['B'].default_value = (1, 1, 1, 1)  # White
            links.new(current_base_color, lighten.inputs['A'])
            links.new(lighten.outputs['Result'], damage_color_mix.inputs['A'])
        else:
            # Lighten the default color
            base_color = tuple(current_base_color)
            lightened = tuple(min(c * 1.2, 1.0) for c in base_color[:3]) + (base_color[3],)
            damage_color_mix.inputs['A'].default_value = lightened
        
        # Connect to base color
        links.new(damage_color_mix.outputs['Result'], base_node.inputs['Base Color'])
        
        # === ROUGHNESS VARIATION ===
        roughness_mix = nodes.new(type='ShaderNodeMix')
        roughness_mix.data_type = 'FLOAT'
        roughness_mix.location = (-400, -2000)
        
        # Get current roughness
        current_roughness = base_node.inputs['Roughness'].default_value
        roughness_mix.inputs['A'].default_value = current_roughness
        roughness_mix.inputs['B'].default_value = min(current_roughness + 0.4, 1.0)  # Damaged areas much rougher
        
        links.new(damage_scale.outputs['Value'], roughness_mix.inputs['Factor'])
        links.new(roughness_mix.outputs['Result'], base_node.inputs['Roughness'])
        
        return base_node
    
    def _add_rounded_edges(self, mat, base_node, **kwargs):
        """Add rounded edges effect using geometry-based bump mapping."""
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        rounding_amount = kwargs.get('rounded_amount', 0.5)
        
        # Geometry node for edge detection
        geometry = nodes.new(type='ShaderNodeNewGeometry')
        geometry.location = (-800, -2400)
        
        # Use Pointiness to detect edges and corners
        # Pointiness gives positive values at convex areas (edges/corners)
        # and negative values at concave areas
        
        # Color ramp to control edge rounding
        edge_ramp = nodes.new(type='ShaderNodeValToRGB')
        edge_ramp.location = (-600, -2400)
        edge_ramp.color_ramp.interpolation = 'EASE'
        
        # Adjust threshold based on rounding amount
        threshold = 0.5 - (rounding_amount * 0.3)
        edge_ramp.color_ramp.elements[0].position = threshold
        edge_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        edge_ramp.color_ramp.elements[1].position = min(threshold + 0.4, 1.0)
        edge_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        
        links.new(geometry.outputs['Pointiness'], edge_ramp.inputs['Fac'])
        
        # Scale the effect
        multiply = nodes.new(type='ShaderNodeMath')
        multiply.location = (-400, -2400)
        multiply.operation = 'MULTIPLY'
        multiply.inputs[1].default_value = rounding_amount
        
        links.new(edge_ramp.outputs['Color'], multiply.inputs[0])
        
        # Check if there's already a bump/normal connected
        current_normal = None
        if base_node.inputs['Normal'].links:
            # There's existing normal data (from damage, etc)
            current_normal = base_node.inputs['Normal'].links[0].from_socket
            links.remove(base_node.inputs['Normal'].links[0])
        
        # Create bump node for edge rounding
        bump_round = nodes.new(type='ShaderNodeBump')
        bump_round.location = (-200, -2400)
        bump_round.inputs['Strength'].default_value = 0.3 * rounding_amount
        bump_round.inputs['Distance'].default_value = 0.02
        
        links.new(multiply.outputs['Value'], bump_round.inputs['Height'])
        
        # If there was existing normal data, combine them
        if current_normal:
            # Connect existing normal to bump's Normal input (chaining)
            links.new(current_normal, bump_round.inputs['Normal'])
        
        # Connect rounded bump to shader
        links.new(bump_round.outputs['Normal'], base_node.inputs['Normal'])
        
        return base_node
    
    def apply_material_to_object(self, obj, material, apply_to='ALL'):
        """
        Apply material to object.
        
        Args:
            obj: Blender object
            material: Material to apply
            apply_to: 'ALL', 'FACE', or 'DIGIT' (for dice objects with multiple materials)
        """
        if apply_to == 'ALL':
            # Clear and add material
            obj.data.materials.clear()
            obj.data.materials.append(material)
        elif apply_to == 'FACE':
            # Replace first material slot (face material)
            if len(obj.data.materials) > 0:
                obj.data.materials[0] = material
            else:
                obj.data.materials.append(material)
        elif apply_to == 'DIGIT':
            # Replace second material slot (digit material)
            if len(obj.data.materials) > 1:
                obj.data.materials[1] = material
            else:
                # Add empty slot first if needed
                while len(obj.data.materials) < 2:
                    obj.data.materials.append(None)
                obj.data.materials[1] = material
        
        # Set object shadow visibility for transparent materials (Blender 4.2+)
        if hasattr(obj, 'visible_shadow'):
            # Check if material uses transparency
            if material.use_nodes:
                # Assume materials with transmission are transparent
                for node in material.node_tree.nodes:
                    if node.type == 'BSDF_PRINCIPLED':
                        if hasattr(node.inputs.get('Transmission Weight'), 'default_value'):
                            if node.inputs['Transmission Weight'].default_value > 0.5:
                                obj.visible_shadow = True  # Can adjust based on preference
                                break
        
        self._report(f"Applied material '{material.name}' to {obj.name}")
    
    def create_preset_material(self, preset_name, obj=None, apply_to='ALL'):
        """
        Create and optionally apply a preset material.
        
        Args:
            preset_name: Name of the preset
            obj: Optional object to apply to
            apply_to: Where to apply material
        
        Returns:
            Created material
        """
        presets = {
            'chessex_gemini': {
                'name': 'Chessex Gemini',
                'type': 'acrylic',
                'color': (0.8, 0.2, 0.3, 1.0),
                'swirl_effect': True,
                'swirl_colors': [
                    (0.0, (0.8, 0.2, 0.3, 1.0)),
                    (0.5, (0.3, 0.2, 0.8, 1.0)),
                    (1.0, (0.8, 0.2, 0.3, 1.0))
                ],
                'swirl_scale': 4.0,
                'swirl_distortion': 8.0,
            },
            'galaxy': {
                'name': 'Galaxy Dice',
                'type': 'transparent',
                'color': (0.05, 0.05, 0.2, 1.0),
                'transparency': 0.8,
                'galaxy_effect': True,
                'galaxy_scale': 80.0,  # Reduced for more visible dots
                'galaxy_density': 0.92,  # Lower = more dots
                'galaxy_color': (0.5, 0.8, 1.0, 1.0),  # Brighter blue
                'galaxy_emission': True,
                'galaxy_emission_strength': 3.0,  # Much brighter
                'galaxy_intensity': 1.0,
            },
            'crystal_clear': {
                'name': 'Crystal Clear',
                'type': 'transparent',
                'color': (1.0, 1.0, 1.0, 1.0),
                'transparency': 0.98,
                'roughness': 0.01,
                'ior': 1.49,
            },
            'ancient_bone': {
                'name': 'Ancient Bone',
                'type': 'abs',
                'color': (0.9, 0.85, 0.7, 1.0),
                'roughness': 0.6,
                'damage_level': 0.7,
                'edge_wear': True,
                'cloudy_effect': True,
                'cloud_color': (0.7, 0.6, 0.5, 1.0),
                'cloud_intensity': 0.3,
            },
            'molten_lava': {
                'name': 'Molten Lava',
                'type': 'acrylic',
                'color': (1.0, 0.3, 0.0, 1.0),
                'gradient_effect': True,
                'gradient_type': 'spherical',  # Better for dice
                'gradient_color1': (1.0, 0.9, 0.1, 1.0),  # Bright yellow-orange
                'gradient_color2': (0.7, 0.05, 0.0, 1.0),  # Deep red
                'gradient_intensity': 1.0,
            },
            'ocean_depths': {
                'name': 'Ocean Depths',
                'type': 'translucent',
                'color': (0.0, 0.4, 0.6, 1.0),
                'transparency': 0.6,
                'subsurface': 0.4,
                'swirl_effect': True,
                'swirl_colors': [
                    (0.0, (0.0, 0.3, 0.5, 1.0)),
                    (0.5, (0.0, 0.5, 0.7, 1.0)),
                    (1.0, (0.1, 0.6, 0.8, 1.0))
                ],
                'galaxy_effect': True,
                'galaxy_scale': 120.0,
                'galaxy_density': 0.93,  # More visible shimmer
                'galaxy_color': (0.8, 0.95, 1.0, 1.0),
                'galaxy_emission': True,
                'galaxy_emission_strength': 1.5,
            },
            'emerald_forest': {
                'name': 'Emerald Forest',
                'type': 'translucent',
                'color': (0.1, 0.6, 0.2, 1.0),
                'transparency': 0.5,
                'subsurface': 0.3,
                'cloudy_effect': True,
                'cloud_color': (0.2, 0.8, 0.3, 1.0),
                'cloud_intensity': 0.4,
            },
            'amethyst': {
                'name': 'Amethyst',
                'type': 'transparent',
                'color': (0.6, 0.2, 0.8, 1.0),
                'transparency': 0.85,
                'ior': 1.544,
                'cloudy_effect': True,
                'cloud_color': (0.7, 0.3, 0.9, 1.0),
                'cloud_intensity': 0.25,
            },
            'gold_glitter': {
                'name': 'Gold Glitter',
                'type': 'acrylic',
                'color': (0.9, 0.7, 0.2, 1.0),
                'galaxy_effect': True,
                'galaxy_scale': 60.0,  # More glitter
                'galaxy_density': 0.88,  # Much more visible
                'galaxy_color': (1.0, 0.95, 0.6, 1.0),
                'galaxy_emission': True,
                'galaxy_emission_strength': 2.5,
            },
            'midnight_stars': {
                'name': 'Midnight Stars',
                'type': 'abs',
                'color': (0.05, 0.05, 0.15, 1.0),
                'galaxy_effect': True,
                'galaxy_scale': 150.0,  # Bigger scale = fewer but larger stars
                'galaxy_density': 0.96,  # More stars visible
                'galaxy_color': (1.0, 1.0, 1.0, 1.0),
                'galaxy_emission': True,
                'galaxy_emission_strength': 4.0,  # Very bright stars
            },
        }
        
        if preset_name not in presets:
            self._report(f"Preset '{preset_name}' not found", 'WARNING')
            return None
        
        preset = presets[preset_name]
        mat_name = preset.pop('name')
        mat_type = preset.pop('type')
        color = preset.pop('color')
        
        # Create material with preset parameters
        mat = self.create_material(mat_name, mat_type, color, **preset)
        
        # Apply if object provided
        if obj:
            self.apply_material_to_object(obj, mat, apply_to)
        
        self._report(f"Created preset material: {mat_name}")
        return mat
    
    def get_available_presets(self):
        """Return list of available preset names."""
        return [
            'chessex_gemini',
            'galaxy',
            'crystal_clear',
            'ancient_bone',
            'molten_lava',
            'ocean_depths',
            'emerald_forest',
            'amethyst',
            'gold_glitter',
            'midnight_stars',
        ]


# Blender UI Integration
bl_info = {
    "name": "Dice Material Generator",
    "author": "Dice Material Generator",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > Dice Materials",
    "description": "Generate realistic dice materials with effects",
    "category": "Material",
}


class DICEMAT_OT_CreateMaterial(bpy.types.Operator):
    """Create a custom dice material"""
    bl_idname = "dicemat.create_material"
    bl_label = "Create Material"
    bl_options = {'REGISTER', 'UNDO'}
    
    # No operator properties - using scene properties instead
    
    def execute(self, context):
        scene = context.scene
        generator = DiceMaterialGenerator(
            report_func=lambda msg_type, msg: self.report(msg_type, msg)
        )
        
        # Build kwargs from scene properties
        kwargs = {
            'roughness': scene.dicemat_roughness,
            'transparency': scene.dicemat_transparency,
            'galaxy_effect': scene.dicemat_galaxy,
            'galaxy_scale': scene.dicemat_galaxy_scale,
            'galaxy_density': scene.dicemat_galaxy_density,
            'galaxy_color': tuple(scene.dicemat_galaxy_color),
            'galaxy_emission': True,
            'galaxy_emission_strength': scene.dicemat_galaxy_emission,
            'galaxy_intensity': 0.5,  # Reduced default for additive mode
            'gradient_effect': scene.dicemat_gradient,
            'gradient_color1': tuple(scene.dicemat_color),
            'gradient_color2': tuple(scene.dicemat_gradient_color2),
            'swirl_effect': scene.dicemat_swirl,
            'swirl_colors': [
                (0.0, tuple(scene.dicemat_swirl_color1)),
                (0.5, tuple(scene.dicemat_swirl_color2)),
                (1.0, tuple(scene.dicemat_swirl_color3))
            ],
            'cloudy_effect': scene.dicemat_cloudy,
            'cloud_color': tuple(scene.dicemat_cloudy_color),
            'damage_level': scene.dicemat_damage,
            'edge_wear': scene.dicemat_edge_wear,
            'rounded_edges': scene.dicemat_rounded,
            'rounded_amount': scene.dicemat_rounded_amount,
        }
        
        # Create material
        mat = generator.create_material(
            f"DiceMat_{scene.dicemat_type}",
            scene.dicemat_type,
            tuple(scene.dicemat_color),
            **kwargs
        )
        
        # Apply to selected objects using scene's apply_to setting
        for obj in context.selected_objects:
            if obj.type == 'MESH':
                generator.apply_material_to_object(obj, mat, scene.dicemat_custom_apply_to)
        
        self.report({'INFO'}, f"Created material: {mat.name}")
        return {'FINISHED'}


class DICEMAT_OT_ApplyPreset(bpy.types.Operator):
    """Apply a preset dice material"""
    bl_idname = "dicemat.apply_preset"
    bl_label = "Apply Preset"
    bl_options = {'REGISTER', 'UNDO'}
    
    preset_name: bpy.props.EnumProperty(
        name="Preset",
        items=[
            ('chessex_gemini', 'Chessex Gemini', 'Two-color swirl effect'),
            ('galaxy', 'Galaxy', 'Dark with colorful sparkles'),
            ('crystal_clear', 'Crystal Clear', 'Pure transparent'),
            ('ancient_bone', 'Ancient Bone', 'Ivory with wear'),
            ('molten_lava', 'Molten Lava', 'Orange-red gradient'),
            ('ocean_depths', 'Ocean Depths', 'Blue-green with shimmer'),
            ('emerald_forest', 'Emerald Forest', 'Green translucent'),
            ('amethyst', 'Amethyst', 'Purple gemstone'),
            ('gold_glitter', 'Gold Glitter', 'Gold with sparkles'),
            ('midnight_stars', 'Midnight Stars', 'Dark with white stars'),
        ],
        default='galaxy'
    )
    
    apply_to: bpy.props.EnumProperty(
        name="Apply To",
        items=[
            ('ALL', 'All Faces', 'Apply to entire object'),
            ('FACE', 'Dice Faces', 'Apply only to face material slot'),
            ('DIGIT', 'Digit Insets', 'Apply only to digit material slot'),
        ],
        default='FACE'
    )
    
    def execute(self, context):
        generator = DiceMaterialGenerator(
            report_func=lambda msg_type, msg: self.report(msg_type, msg)
        )
        
        # Apply to selected objects
        for obj in context.selected_objects:
            if obj.type == 'MESH':
                generator.create_preset_material(self.preset_name, obj, self.apply_to)
        
        if not context.selected_objects:
            self.report({'WARNING'}, "No objects selected")
        
        return {'FINISHED'}


class DICEMAT_PT_MainPanel(bpy.types.Panel):
    """Main panel for dice material generator"""
    bl_label = "Dice Material Generator"
    bl_idname = "DICEMAT_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Dice Materials"
    
    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        # Version info
        version_str = f"v{bl_info['version'][0]}.{bl_info['version'][1]}.{bl_info['version'][2]}"
        layout.label(text=f"Material Generator {version_str}", icon='MATERIAL')
        layout.separator()
        
        # Preset materials
        box = layout.box()
        box.label(text="Preset Materials", icon='PRESET')
        
        op = box.operator("dicemat.apply_preset", text="Apply Preset")
        op.preset_name = scene.dicemat_preset
        op.apply_to = scene.dicemat_apply_to
        
        box.prop(scene, "dicemat_preset")
        box.prop(scene, "dicemat_apply_to")
        
        layout.separator()
        
        # Custom material
        box = layout.box()
        box.label(text="Custom Material", icon='NODE_MATERIAL')
        
        box.operator("dicemat.create_material", text="Create Custom Material")
        
        box.prop(scene, "dicemat_type")
        box.prop(scene, "dicemat_color")
        box.prop(scene, "dicemat_roughness")
        
        if scene.dicemat_type in ['transparent', 'translucent', 'frosted']:
            box.prop(scene, "dicemat_transparency")
        
        # Effects section
        box.label(text="Special Effects:")
        col = box.column(align=True)
        col.prop(scene, "dicemat_galaxy")
        if scene.dicemat_galaxy:
            col.prop(scene, "dicemat_galaxy_scale")
            col.prop(scene, "dicemat_galaxy_density")
            col.prop(scene, "dicemat_galaxy_color")
            col.prop(scene, "dicemat_galaxy_emission")
        
        col.prop(scene, "dicemat_gradient")
        if scene.dicemat_gradient:
            col.prop(scene, "dicemat_gradient_color2")
        
        col.prop(scene, "dicemat_swirl")
        if scene.dicemat_swirl:
            col.prop(scene, "dicemat_swirl_color1")
            col.prop(scene, "dicemat_swirl_color2")
            col.prop(scene, "dicemat_swirl_color3")
        
        col.prop(scene, "dicemat_cloudy")
        if scene.dicemat_cloudy:
            col.prop(scene, "dicemat_cloudy_color")
        
        # Damage section
        box.label(text="Damage & Wear:")
        col = box.column(align=True)
        col.prop(scene, "dicemat_damage")
        if scene.dicemat_damage > 0:
            col.prop(scene, "dicemat_edge_wear")
        
        # Geometry section
        box.label(text="Geometry Effects:")
        col = box.column(align=True)
        col.prop(scene, "dicemat_rounded")
        if scene.dicemat_rounded:
            col.prop(scene, "dicemat_rounded_amount")
        
        box.prop(scene, "dicemat_custom_apply_to")


# Properties
def register_properties():
    # Preset properties
    bpy.types.Scene.dicemat_preset = bpy.props.EnumProperty(
        name="Preset",
        items=[
            ('chessex_gemini', 'Chessex Gemini', ''),
            ('galaxy', 'Galaxy', ''),
            ('crystal_clear', 'Crystal Clear', ''),
            ('ancient_bone', 'Ancient Bone', ''),
            ('molten_lava', 'Molten Lava', ''),
            ('ocean_depths', 'Ocean Depths', ''),
            ('emerald_forest', 'Emerald Forest', ''),
            ('amethyst', 'Amethyst', ''),
            ('gold_glitter', 'Gold Glitter', ''),
            ('midnight_stars', 'Midnight Stars', ''),
        ],
        default='galaxy'
    )
    
    bpy.types.Scene.dicemat_apply_to = bpy.props.EnumProperty(
        name="Apply To",
        items=[
            ('ALL', 'All Faces', ''),
            ('FACE', 'Dice Faces', ''),
            ('DIGIT', 'Digit Insets', ''),
        ],
        default='FACE'
    )
    
    # Custom material properties
    bpy.types.Scene.dicemat_type = bpy.props.EnumProperty(
        name="Type",
        items=[
            ('abs', 'ABS Plastic', ''),
            ('acrylic', 'Glossy Acrylic', ''),
            ('transparent', 'Transparent', ''),
            ('translucent', 'Translucent', ''),
            ('frosted', 'Frosted', ''),
        ],
        default='acrylic'
    )
    
    bpy.types.Scene.dicemat_color = bpy.props.FloatVectorProperty(
        name="Color",
        subtype='COLOR',
        size=4,
        default=(0.8, 0.2, 0.2, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_roughness = bpy.props.FloatProperty(
        name="Roughness",
        default=0.2,
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_transparency = bpy.props.FloatProperty(
        name="Transparency",
        default=0.5,
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_galaxy = bpy.props.BoolProperty(
        name="Galaxy Effect",
        default=False
    )
    
    bpy.types.Scene.dicemat_galaxy_scale = bpy.props.FloatProperty(
        name="Scale",
        description="Particle scale - lower = more particles, higher = fewer larger particles",
        default=100.0,
        min=1.0,
        max=1000.0
    )
    
    bpy.types.Scene.dicemat_galaxy_density = bpy.props.FloatProperty(
        name="Density",
        description="Particle density - lower = more visible particles, higher = fewer particles",
        default=0.95,
        min=0.0,
        max=0.999
    )
    
    bpy.types.Scene.dicemat_galaxy_color = bpy.props.FloatVectorProperty(
        name="Galaxy Color",
        description="Color of the galaxy particles/sparkles",
        subtype='COLOR',
        size=4,
        default=(1.0, 0.8, 0.3, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_galaxy_emission = bpy.props.FloatProperty(
        name="Emission Strength",
        description="How much the particles glow (0 = no glow, higher = brighter)",
        default=2.0,
        min=0.0,
        max=10.0
    )
    
    bpy.types.Scene.dicemat_gradient = bpy.props.BoolProperty(
        name="Gradient Effect",
        default=False
    )
    
    bpy.types.Scene.dicemat_gradient_color2 = bpy.props.FloatVectorProperty(
        name="Gradient Color 2",
        subtype='COLOR',
        size=4,
        default=(0.2, 0.2, 0.8, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_swirl = bpy.props.BoolProperty(
        name="Swirl Effect",
        default=False
    )
    
    bpy.types.Scene.dicemat_swirl_color1 = bpy.props.FloatVectorProperty(
        name="Swirl Color 1",
        subtype='COLOR',
        size=4,
        default=(1.0, 0.0, 0.5, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_swirl_color2 = bpy.props.FloatVectorProperty(
        name="Swirl Color 2",
        subtype='COLOR',
        size=4,
        default=(0.5, 0.0, 1.0, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_swirl_color3 = bpy.props.FloatVectorProperty(
        name="Swirl Color 3",
        subtype='COLOR',
        size=4,
        default=(0.0, 0.5, 1.0, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_cloudy = bpy.props.BoolProperty(
        name="Cloudy Effect",
        default=False
    )
    
    bpy.types.Scene.dicemat_cloudy_color = bpy.props.FloatVectorProperty(
        name="Cloud Color",
        subtype='COLOR',
        size=4,
        default=(1.0, 1.0, 1.0, 1.0),
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_damage = bpy.props.FloatProperty(
        name="Damage Level",
        default=0.0,
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_edge_wear = bpy.props.BoolProperty(
        name="Edge Wear",
        default=True
    )
    
    bpy.types.Scene.dicemat_rounded = bpy.props.BoolProperty(
        name="Rounded Edges",
        description="Make edges and corners appear smooth and rounded",
        default=False
    )
    
    bpy.types.Scene.dicemat_rounded_amount = bpy.props.FloatProperty(
        name="Rounding Amount",
        description="How much to round the edges (0 = none, 1 = maximum)",
        default=0.5,
        min=0.0,
        max=1.0
    )
    
    bpy.types.Scene.dicemat_custom_apply_to = bpy.props.EnumProperty(
        name="Apply To",
        items=[
            ('ALL', 'All Faces', ''),
            ('FACE', 'Dice Faces', ''),
            ('DIGIT', 'Digit Insets', ''),
        ],
        default='ALL'
    )


def unregister_properties():
    del bpy.types.Scene.dicemat_preset
    del bpy.types.Scene.dicemat_apply_to
    del bpy.types.Scene.dicemat_type
    del bpy.types.Scene.dicemat_color
    del bpy.types.Scene.dicemat_roughness
    del bpy.types.Scene.dicemat_transparency
    del bpy.types.Scene.dicemat_galaxy
    del bpy.types.Scene.dicemat_galaxy_scale
    del bpy.types.Scene.dicemat_galaxy_density
    del bpy.types.Scene.dicemat_galaxy_color
    del bpy.types.Scene.dicemat_galaxy_emission
    del bpy.types.Scene.dicemat_gradient
    del bpy.types.Scene.dicemat_gradient_color2
    del bpy.types.Scene.dicemat_swirl
    del bpy.types.Scene.dicemat_swirl_color1
    del bpy.types.Scene.dicemat_swirl_color2
    del bpy.types.Scene.dicemat_swirl_color3
    del bpy.types.Scene.dicemat_cloudy
    del bpy.types.Scene.dicemat_cloudy_color
    del bpy.types.Scene.dicemat_damage
    del bpy.types.Scene.dicemat_edge_wear
    del bpy.types.Scene.dicemat_rounded
    del bpy.types.Scene.dicemat_rounded_amount
    del bpy.types.Scene.dicemat_custom_apply_to


def register():
    register_properties()
    bpy.utils.register_class(DICEMAT_OT_CreateMaterial)
    bpy.utils.register_class(DICEMAT_OT_ApplyPreset)
    bpy.utils.register_class(DICEMAT_PT_MainPanel)


def unregister():
    bpy.utils.unregister_class(DICEMAT_PT_MainPanel)
    bpy.utils.unregister_class(DICEMAT_OT_ApplyPreset)
    bpy.utils.unregister_class(DICEMAT_OT_CreateMaterial)
    unregister_properties()


if __name__ == "__main__":
    try:
        register()
    except:
        # Running as script - demonstrate material creation
        generator = DiceMaterialGenerator()
        
        # Create some example materials
        print("Creating example dice materials...")
        
        # Galaxy dice
        galaxy_mat = generator.create_preset_material('galaxy')
        print(f"Created: {galaxy_mat.name}")
        
        # Chessex Gemini
        gemini_mat = generator.create_preset_material('chessex_gemini')
        print(f"Created: {gemini_mat.name}")
        
        # Ocean Depths
        ocean_mat = generator.create_preset_material('ocean_depths')
        print(f"Created: {ocean_mat.name}")
        
        print("\nMaterials created! Apply them to objects in the Material Properties panel.")

