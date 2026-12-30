"""
Blender Dice Generator
Creates various polyhedral dice (d4, d6, d8, d10, d12, d20) with inset digits,
UV mapping, and customizable materials and fonts.
"""

import bpy
import bmesh
from mathutils import Vector
import math


class DiceGenerator:
    """Generator for creating various types of dice with inset digits."""
    
    def __init__(self, font_path=None, digit_depth=0.05, digit_size=0.6, report_func=None):
        """
        Initialize the dice generator.
        
        Args:
            font_path: Path to font file (None uses default)
            digit_depth: How deep to inset the digits
            digit_size: Size of the digits relative to face
            report_func: Optional function to report messages (for UI feedback)
        """
        self.font_path = font_path
        self.digit_depth = digit_depth
        self.digit_size = digit_size
        self.report_func = report_func
    
    def _report(self, message, type='INFO'):
        """Report a message using the provided report function or print."""
        if self.report_func:
            # report_func expects (type_dict, message) format
            try:
                self.report_func({type}, message)
            except Exception as e:
                # Fallback to print if report fails
                print(f"[{type}] {message} (report error: {e})")
        else:
            print(f"[{type}] {message}")
        
    def clear_scene(self):
        """Clear all mesh objects from the scene."""
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False, confirm=False)
        
    def get_font(self):
        """Get the font object, loading from path if specified."""
        if self.font_path:
            return bpy.data.fonts.load(self.font_path)
        return None
    
    def create_text_object(self, text, size, location, rotation=None, face_normal=None):
        """Create a text object for digit inset."""
        bpy.ops.object.text_add(location=(0, 0, 0))  # Create at origin first
        text_obj = bpy.context.active_object
        text_obj.data.body = text
        text_obj.data.size = size
        text_obj.data.align_x = 'CENTER'
        text_obj.data.align_y = 'CENTER'
        # Extrude text to ensure it's thick enough for boolean operation
        # Make it at least as deep as digit_depth, plus some extra for safety
        text_obj.data.extrude = max(self.digit_depth * 3, 0.1)
        
        if self.font_path:
            text_obj.data.font = self.get_font()
        
        # Apply rotation and position
        if rotation is not None:
            text_obj.rotation_euler = rotation
            # Add 180° rotation around Y axis to flip text horizontally
            text_obj.rotation_euler.rotate_axis('Y', math.pi)
        text_obj.location = location
        
        # Convert to mesh
        bpy.context.view_layer.objects.active = text_obj
        bpy.ops.object.convert(target='MESH')
        
        # Update mesh to ensure it's valid
        text_obj.data.update()
        
        return text_obj
    
    def align_text_to_face(self, text_obj, face_normal, face_center):
        """Align text object to face normal."""
        from mathutils import Euler, Quaternion
        
        # Text objects in Blender have their front face along -Z axis
        # We want to align -Z with face_normal (so text faces outward from face)
        target_normal = face_normal.normalized()
        
        # Text's default forward is -Z, we want it to point along face_normal
        default_forward = Vector((0, 0, -1))
        
        # Calculate rotation quaternion
        rot_quat = default_forward.rotation_difference(target_normal)
        
        # Apply rotation - but we need to account for text's default orientation
        # Text objects are created facing -Z, so we rotate to align with face_normal
        text_obj.rotation_euler = rot_quat.to_euler('XYZ')
        
        # Move to face center
        text_obj.location = face_center
    
    def inset_digit(self, face_center, face_normal, face_size, digit, dice_obj):
        """Inset a digit into a face using boolean operation."""
        # Calculate text size based on face size
        text_size = face_size * self.digit_size
        
        # Ensure minimum text size
        if text_size < 0.01:
            text_size = 0.01
        
        # Calculate rotation to align text with face
        # Use a proper orientation matrix with consistent up vector
        from mathutils import Matrix
        target_normal = face_normal.normalized()
        
        # Choose a consistent up vector (prefer world Z, but adjust if parallel to normal)
        world_up = Vector((0, 0, 1))
        if abs(target_normal.dot(world_up)) > 0.99:
            # If normal is parallel to Z, use Y as up
            world_up = Vector((0, 1, 0))
        
        # Calculate right vector (perpendicular to both normal and up)
        right = target_normal.cross(world_up).normalized()
        # Recalculate up vector to be perpendicular to both
        up = right.cross(target_normal).normalized()
        
        # Build rotation matrix: right=X, up=Y, -normal=Z (text faces -Z)
        rot_matrix = Matrix((
            right,
            up,
            -target_normal
        )).transposed().to_4x4()
        
        rotation = rot_matrix.to_euler('XYZ')
        
        # Position text at face center, offset outward along normal
        # Use a larger offset to ensure it intersects properly
        offset_distance = max(0.01, self.digit_depth * 2)
        text_location = face_center + face_normal * offset_distance
        
        # Calculate dice center from mesh vertices (more accurate than object location)
        bm_temp = bmesh.new()
        bm_temp.from_mesh(dice_obj.data)
        bm_temp.verts.ensure_lookup_table()
        if bm_temp.verts:
            dice_center = sum((v.co for v in bm_temp.verts), Vector()) / len(bm_temp.verts)
        else:
            dice_center = Vector(dice_obj.location)
        bm_temp.free()
        
        # Calculate original face distance from dice center
        original_face_distance = (face_center - dice_center).length
        
        # Create text object with rotation and face normal for correct orientation
        text_obj = self.create_text_object(str(digit), text_size, text_location, rotation, face_normal)
        
        # Ensure text object is visible and in the right collection
        text_obj.hide_set(False)
        text_obj.hide_viewport = False
        text_obj.hide_render = False
        
        # Make sure both objects are selected and active for boolean
        bpy.context.view_layer.objects.active = dice_obj
        dice_obj.select_set(True)
        text_obj.select_set(True)
        
        # Boolean difference to inset digit
        bool_mod = dice_obj.modifiers.new(name=f"DigitInset_{digit}", type='BOOLEAN')
        bool_mod.operation = 'DIFFERENCE'
        bool_mod.object = text_obj
        bool_mod.solver = 'EXACT'
        
        # Apply modifier
        try:
            bpy.ops.object.modifier_apply(modifier=f"DigitInset_{digit}")
        except Exception as e:
            # If boolean fails, try with FLOAT solver
            bool_mod.solver = 'FLOAT'
            try:
                bpy.ops.object.modifier_apply(modifier=f"DigitInset_{digit}")
            except:
                # Remove the modifier if it still fails
                dice_obj.modifiers.remove(bool_mod)
                bpy.data.objects.remove(text_obj, do_unlink=True)
                return dice_obj
        
        # Delete text object
        bpy.data.objects.remove(text_obj, do_unlink=True)
        
        # Update mesh to ensure face data is current
        dice_obj.data.update()
        
        # NEW APPROACH: Find deepest faces within digit bounds
        if len(dice_obj.data.materials) < 2:
            self._report(f"Digit '{digit}': Skipping material assignment - not enough materials ({len(dice_obj.data.materials)})", 'WARNING')
            return dice_obj
        
        self._report(f"Digit '{digit}': Starting depth-based bottom face detection (materials: {len(dice_obj.data.materials)})")
        
        # Update mesh and ensure we're in object mode
        dice_obj.data.update()
        bpy.context.view_layer.objects.active = dice_obj
        bpy.ops.object.mode_set(mode='OBJECT')
        
        # Use bmesh to work with faces
        bm = bmesh.new()
        bm.from_mesh(dice_obj.data)
        bm.faces.ensure_lookup_table()
        
        original_normal_normalized = face_normal.normalized()
        
        # Strategy: Find faces that are part of the digit inset:
        # 1. BOTTOM faces: Within bounds, normals pointing outward, deepest layer
        # 2. WALL faces: Within bounds, normals perpendicular to original face
        
        # Step 1: Find all candidate faces within the digit region
        bottom_candidates = []
        wall_candidates = []
        search_radius = text_size * 0.7  # Tighter bounds to avoid adjacent faces
        
        for face in bm.faces:
            face_center_current = face.calc_center_median()
            
            # Calculate horizontal distance from original face center
            to_face = face_center_current - face_center
            horizontal_component = to_face - to_face.project(original_normal_normalized)
            horizontal_dist = horizontal_component.length
            
            # Must be within horizontal bounds
            if horizontal_dist > search_radius:
                continue
            
            # Calculate depth (how far inward along the normal)
            depth = -to_face.dot(original_normal_normalized)  # Negative because inward
            
            # Must have positive depth (inward) and not be too deep
            if depth < 0 or depth > self.digit_depth * 3.0:
                continue
            
            # Check face normal orientation
            face_normal_normalized = face.normal.normalized()
            normal_dot = face_normal_normalized.dot(original_normal_normalized)
            
            # Classify based on normal direction
            if normal_dot > 0.7:
                # Normal points outward (parallel to original) - BOTTOM face candidate
                # Must be significantly deep and well-aligned
                if depth > self.digit_depth * 0.2:  # Must be reasonably deep
                    bottom_candidates.append({
                        'face': face,
                        'depth': depth,
                        'normal_dot': normal_dot,
                        'horizontal_dist': horizontal_dist
                    })
            elif abs(normal_dot) < 0.5:
                # Normal is perpendicular - WALL face candidate
                # Must have significant depth and be close to center
                if depth > self.digit_depth * 0.25 and horizontal_dist < search_radius * 0.8:
                    wall_candidates.append({
                        'face': face,
                        'depth': depth,
                        'normal_dot': normal_dot,
                        'horizontal_dist': horizontal_dist
                    })
        
        # Step 2: Select the deepest layer of BOTTOM faces
        digit_faces = []
        max_depth = 0
        
        if bottom_candidates:
            # Sort by depth (deepest first)
            bottom_candidates.sort(key=lambda x: x['depth'], reverse=True)
            max_depth = bottom_candidates[0]['depth']
            depth_tolerance = self.digit_depth * 0.35  # Tolerance for grouping bottom faces
            
            # Select all bottom faces at or near maximum depth
            for candidate in bottom_candidates:
                if candidate['depth'] >= max_depth - depth_tolerance:
                    candidate['face'].material_index = 1
                    digit_faces.append(candidate['face'].index)
                    self._report(f"Digit '{digit}': BOTTOM face - depth: {candidate['depth']:.4f}, normal_dot: {candidate['normal_dot']:.4f}")
        
        # Step 3: Assign digit material to all WALL faces
        for candidate in wall_candidates:
            candidate['face'].material_index = 1
            digit_faces.append(candidate['face'].index)
            self._report(f"Digit '{digit}': WALL face - depth: {candidate['depth']:.4f}, normal_dot: {candidate['normal_dot']:.4f}")
        
        # Write bmesh back
        bm.to_mesh(dice_obj.data)
        bm.free()
        
        # Update mesh
        dice_obj.data.update()
        
        # Log results
        bottom_count = len([f for f in digit_faces[:len(bottom_candidates)] if bottom_candidates])
        wall_count = len(wall_candidates)
        
        if digit_faces:
            self._report(f"Digit '{digit}': Assigned digit material to {len(digit_faces)} face(s) ({bottom_count} bottom, {wall_count} walls, max_depth: {max_depth:.4f})")
        else:
            self._report(f"Digit '{digit}': No digit faces found", 'WARNING')
        
        return dice_obj
    
    def create_d4(self, size=1.0):
        """Create a tetrahedron (d4) with vertex-based numbering."""
        # Create tetrahedron manually with proper geometry
        bm = bmesh.new()
        
        # Tetrahedron vertices (regular tetrahedron)
        s = size * 1.5
        v1 = bm.verts.new((0, 0, s))
        v2 = bm.verts.new((0, 0.9428*s, -s/3))
        v3 = bm.verts.new((0.8165*s, -0.4714*s, -s/3))
        v4 = bm.verts.new((-0.8165*s, -0.4714*s, -s/3))
        
        # Create faces and track vertex-face relationships
        f1 = bm.faces.new([v1, v2, v3])
        f2 = bm.faces.new([v1, v2, v4])
        f3 = bm.faces.new([v1, v3, v4])
        f4 = bm.faces.new([v2, v3, v4])
        
        # Create mesh object
        mesh = bpy.data.meshes.new("D4")
        bm.to_mesh(mesh)
        bm.free()
        
        obj = bpy.data.objects.new("D4", mesh)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        
        # Fix inconsistent face normals - ensure all point outward
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode='OBJECT')
        
        # Create materials BEFORE insetting digits
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # D4 special case: Each vertex represents a number
        # Place that number on all 3 adjacent faces, near the vertex
        
        # Store vertex positions and their adjacent faces
        vertices_info = [
            {
                'pos': Vector((0, 0, s)),
                'digit': 1,
                'faces': [0, 1, 2]  # f1, f2, f3 (all touch v1)
            },
            {
                'pos': Vector((0, 0.9428*s, -s/3)),
                'digit': 2,
                'faces': [0, 1, 3]  # f1, f2, f4 (all touch v2)
            },
            {
                'pos': Vector((0.8165*s, -0.4714*s, -s/3)),
                'digit': 3,
                'faces': [0, 2, 3]  # f1, f3, f4 (all touch v3)
            },
            {
                'pos': Vector((-0.8165*s, -0.4714*s, -s/3)),
                'digit': 4,
                'faces': [1, 2, 3]  # f2, f3, f4 (all touch v4)
            }
        ]
        
        # Get face data
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        all_faces_data = []
        for face in bm.faces:
            all_faces_data.append({
                'center': face.calc_center_median().copy(),
                'normal': face.normal.copy(),
                'size': face.calc_area() ** 0.5
            })
        
        bm.free()
            
        # For each vertex, place its digit on all 3 adjacent faces
        for vertex_info in vertices_info:
            digit = vertex_info['digit']
            vertex_pos = vertex_info['pos']
            
            # Place digit on each adjacent face
            for face_idx in vertex_info['faces']:
                face_data = all_faces_data[face_idx]
                
                # Position digit partway between face center and vertex
                # Closer to center for better fit
                digit_position = face_data['center'] + (vertex_pos - face_data['center']) * 0.55
                
                # Larger digits for better visibility
                digit_size = face_data['size'] * 0.6
                
                # Calculate rotation with vertex as "up" direction
                # This makes the digit readable when the vertex points up
                face_normal = face_data['normal'].normalized()
                to_vertex = (vertex_pos - digit_position).normalized()
                
                # Build rotation matrix with vertex direction as up
                from mathutils import Matrix
                
                # Choose up direction toward the vertex
                world_up = to_vertex
                
                # Calculate right vector
                right = face_normal.cross(world_up).normalized()
                # Recalculate up to be perpendicular
                up = right.cross(face_normal).normalized()
                
                # Build rotation matrix
                rot_matrix = Matrix((
                    right,
                    up,
                    -face_normal
                )).transposed().to_4x4()
                
                custom_rotation = rot_matrix.to_euler('XYZ')
                
                # Create text with custom rotation
                text_size = digit_size * self.digit_size
                if text_size < 0.01:
                    text_size = 0.01
                
                # Balanced offset for proper inset depth on d4
                offset_distance = self.digit_depth * 0.8
                text_location = digit_position + face_normal * offset_distance
                
                # Create and position text with custom orientation
                text_obj = self.create_text_object(str(digit), text_size, text_location, custom_rotation, face_normal)
                
                # Boolean operation (same as inset_digit but with custom position/rotation)
                text_obj.hide_set(False)
                text_obj.hide_viewport = False
                text_obj.hide_render = False
                
                bpy.context.view_layer.objects.active = obj
                obj.select_set(True)
                text_obj.select_set(True)
                
                bool_mod = obj.modifiers.new(name=f"DigitInset_{digit}_{face_idx}", type='BOOLEAN')
                bool_mod.operation = 'DIFFERENCE'
                bool_mod.object = text_obj
                bool_mod.solver = 'EXACT'
                
                try:
                    bpy.ops.object.modifier_apply(modifier=f"DigitInset_{digit}_{face_idx}")
                except:
                    bool_mod.solver = 'FLOAT'
                    try:
                        bpy.ops.object.modifier_apply(modifier=f"DigitInset_{digit}_{face_idx}")
                    except:
                        obj.modifiers.remove(bool_mod)
                
                bpy.data.objects.remove(text_obj, do_unlink=True)
        
        # After all digits are placed, detect and assign digit material to inset faces
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self._assign_d4_digit_materials(obj, vertices_info, all_faces_data)
        
        return obj
    
    def _assign_d4_digit_materials(self, obj, vertices_info, all_faces_data):
        """Assign digit material to d4 inset faces using depth-based detection."""
        if len(obj.data.materials) < 2:
            return
        
        # Update mesh
        obj.data.update()
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='OBJECT')
        
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        # Calculate dice center
        bm.verts.ensure_lookup_table()
        if bm.verts:
            dice_center = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
        else:
            dice_center = Vector()
        
        # For each vertex's digit placements
        for vertex_info in vertices_info:
            vertex_pos = vertex_info['pos']
            
            # For each face adjacent to this vertex
            for face_idx in vertex_info['faces']:
                face_data = all_faces_data[face_idx]
                digit_position = face_data['center'] + (vertex_pos - face_data['center']) * 0.55
                
                text_size = face_data['size'] * 0.45
                search_radius = text_size * self.digit_size * 0.9
                face_normal = face_data['normal'].normalized()
                
                # Use same detection logic as regular inset_digit
                bottom_candidates = []
                wall_candidates = []
                
                for face in bm.faces:
                    face_center = face.calc_center_median()
                    
                    # Horizontal distance from digit position
                    to_face = face_center - digit_position
                    horizontal_component = to_face - to_face.project(face_normal)
                    horizontal_dist = horizontal_component.length
                    
                    if horizontal_dist > search_radius:
                        continue
                    
                    # Depth calculation
                    depth = -to_face.dot(face_normal)
                    
                    if depth < 0 or depth > self.digit_depth * 3.0:
                        continue
                    
                    # Normal alignment
                    face_normal_normalized = face.normal.normalized()
                    normal_dot = face_normal_normalized.dot(face_normal)
                    
                    # Classify as bottom or wall
                    if normal_dot > 0.7:
                        if depth > self.digit_depth * 0.2:
                            bottom_candidates.append({'face': face, 'depth': depth})
                    elif abs(normal_dot) < 0.5:
                        if depth > self.digit_depth * 0.25 and horizontal_dist < search_radius * 0.8:
                            wall_candidates.append({'face': face})
                
                # Assign material to deepest bottom faces
                if bottom_candidates:
                    bottom_candidates.sort(key=lambda x: x['depth'], reverse=True)
                    max_depth = bottom_candidates[0]['depth']
                    depth_tolerance = self.digit_depth * 0.35
                    
                    for candidate in bottom_candidates:
                        if candidate['depth'] >= max_depth - depth_tolerance:
                            candidate['face'].material_index = 1
                
                # Assign material to wall faces
                for candidate in wall_candidates:
                    candidate['face'].material_index = 1
        
        # Write back
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    
    def create_d6(self, size=1.0):
        """Create a cube (d6)."""
        bpy.ops.mesh.primitive_cube_add(size=size*2)
        obj = bpy.context.active_object
        obj.name = "D6"
        
        # Create materials BEFORE insetting digits so material assignment works
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # Store face data BEFORE any boolean operations
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        # Store all face data before modifying
        faces_data = []
        for face in bm.faces:
            faces_data.append({
                'center': face.calc_center_median().copy(),
                'normal': face.normal.copy(),
                'size': face.calc_area() ** 0.5
            })
        
        bm.free()
        
        # Add digits using stored data
        digits = [1, 2, 3, 4, 5, 6]
        for i, stored_data in enumerate(faces_data[:len(digits)]):
            self.inset_digit(
                stored_data['center'],
                stored_data['normal'],
                stored_data['size'],
                digits[i],
                obj
            )
        
        return obj
    
    def create_d8(self, size=1.0):
        """Create an octahedron (d8)."""
        # Create octahedron manually
        bm = bmesh.new()
        
        # Octahedron vertices (regular octahedron)
        s = size * 1.2
        v1 = bm.verts.new((0, 0, s))
        v2 = bm.verts.new((0, 0, -s))
        v3 = bm.verts.new((s, 0, 0))
        v4 = bm.verts.new((-s, 0, 0))
        v5 = bm.verts.new((0, s, 0))
        v6 = bm.verts.new((0, -s, 0))
        
        # Create 8 triangular faces
        bm.faces.new([v1, v3, v5])
        bm.faces.new([v1, v5, v4])
        bm.faces.new([v1, v4, v6])
        bm.faces.new([v1, v6, v3])
        bm.faces.new([v2, v5, v3])
        bm.faces.new([v2, v4, v5])
        bm.faces.new([v2, v6, v4])
        bm.faces.new([v2, v3, v6])
        
        # Create mesh object
        mesh = bpy.data.meshes.new("D8")
        bm.to_mesh(mesh)
        bm.free()
        
        obj = bpy.data.objects.new("D8", mesh)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        
        # Create materials BEFORE insetting digits so material assignment works
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # Store face data BEFORE any boolean operations
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        # Store all face data before modifying
        faces_data = []
        for face in bm.faces:
            faces_data.append({
                'center': face.calc_center_median().copy(),
                'normal': face.normal.copy(),
                'size': face.calc_area() ** 0.5
            })
        
        bm.free()
        
        # Add digits using stored data
        digits = [1, 2, 3, 4, 5, 6, 7, 8]
        for i, stored_data in enumerate(faces_data[:len(digits)]):
            self.inset_digit(
                stored_data['center'],
                stored_data['normal'],
                stored_data['size'],
                digits[i],
                obj
            )
        
        return obj
    
    def create_d10(self, size=1.0):
        """Create a pentagonal trapezohedron (d10) - exactly 10 faces."""
        import math
        
        bm = bmesh.new()
        
        s = size
        
        # D10 with triangular faces:
        # 1 top apex, 5 middle ring, 1 bottom apex = 7 vertices
        # 5 triangles pointing up, 5 triangles pointing down = 10 faces
        
        apex_z = 1.0 * s       # Height of apex points
        ring_r = 1.0 * s       # Radius of middle ring
        
        vertices = []
        
        # Vertex 0: Top apex
        vertices.append(bm.verts.new((0, 0, apex_z)))
        
        # Vertices 1-5: Middle ring (5 points in a pentagon)
        for i in range(5):
            angle = i * 2 * math.pi / 5 - math.pi / 2  # Start at "north"
            x = ring_r * math.cos(angle)
            y = ring_r * math.sin(angle)
            vertices.append(bm.verts.new((x, y, 0)))
        
        # Vertex 6: Bottom apex
        vertices.append(bm.verts.new((0, 0, -apex_z)))
        
        # Create 5 top triangular faces
        # Each connects: top_apex -> ring[i] -> ring[i+1]
        for i in range(5):
            v_top = 0
            v_ring1 = 1 + i
            v_ring2 = 1 + ((i + 1) % 5)
            bm.faces.new([vertices[v_top], vertices[v_ring1], vertices[v_ring2]])
        
        # Create 5 bottom triangular faces
        # Each connects: bottom_apex -> ring[i+1] -> ring[i]
        for i in range(5):
            v_bottom = 6
            v_ring1 = 1 + ((i + 1) % 5)
            v_ring2 = 1 + i
            bm.faces.new([vertices[v_bottom], vertices[v_ring1], vertices[v_ring2]])
        
        # Create mesh and object
        mesh = bpy.data.meshes.new("D10")
        bm.to_mesh(mesh)
        bm.free()
        
        obj = bpy.data.objects.new("D10", mesh)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        
        # Recalculate normals for consistency
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode='OBJECT')
        
        # Update mesh
        obj.data.update()
        
        # Create materials BEFORE insetting digits
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # Store face data BEFORE any boolean operations
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        faces_data = []
        for face in bm.faces:
            faces_data.append({
                'center': face.calc_center_median().copy(),
                'normal': face.normal.copy(),
                'size': face.calc_area() ** 0.5
            })
        
        bm.free()
        
        # Add digits using stored data
        digits = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]  # d10 uses 0-9
        for i, stored_data in enumerate(faces_data):
            self.inset_digit(
                stored_data['center'],
                stored_data['normal'],
                stored_data['size'],
                digits[i],
                obj
            )
        
        return obj
    
    def create_d12(self, size=1.0):
        """Create a dodecahedron (d12) - exactly 12 pentagonal faces."""
        import math
        
        bm = bmesh.new()
        
        s = size * 0.7  # Scale factor for reasonable size
        phi = (1 + math.sqrt(5)) / 2  # Golden ratio ≈ 1.618
        
        # Create 20 vertices using golden ratio coordinates
        # Format: (±1, ±1, ±1), (0, ±φ, ±1/φ), (±1/φ, 0, ±φ), (±φ, ±1/φ, 0)
        
        vertices = []
        
        # 8 vertices from cube corners (±1, ±1, ±1)
        for i in [-1, 1]:
            for j in [-1, 1]:
                for k in [-1, 1]:
                    vertices.append(bm.verts.new((i * s, j * s, k * s)))
        
        # 12 vertices using golden ratio
        # (0, ±φ, ±1/φ)
        for i in [-1, 1]:
            for j in [-1, 1]:
                vertices.append(bm.verts.new((0, i * phi * s, j * s / phi)))
        
        # (±1/φ, 0, ±φ)
        for i in [-1, 1]:
            for j in [-1, 1]:
                vertices.append(bm.verts.new((i * s / phi, 0, j * phi * s)))
        
        # (±φ, ±1/φ, 0)
        for i in [-1, 1]:
            for j in [-1, 1]:
                vertices.append(bm.verts.new((i * phi * s, j * s / phi, 0)))
        
        # Use convex hull to automatically create the correct faces
        # This guarantees a properly formed dodecahedron
        bmesh.ops.convex_hull(bm, input=vertices)
        
        # Ensure faces are not triangulated - merge coplanar faces
        bm.faces.ensure_lookup_table()
        
        # Create mesh and object
        mesh = bpy.data.meshes.new("D12")
        bm.to_mesh(mesh)
        bm.free()
        
        obj = bpy.data.objects.new("D12", mesh)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        
        # Recalculate normals and clean up geometry
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.normals_make_consistent(inside=False)
        # Dissolve any triangulation to get pentagonal faces
        bpy.ops.mesh.dissolve_limited(angle_limit=0.0872665)  # 5 degrees
        bpy.ops.object.mode_set(mode='OBJECT')
        
        # Update mesh after operations
        obj.data.update()
        
        # Create materials BEFORE insetting digits
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # Store face data BEFORE any boolean operations
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        faces_data = []
        for face in bm.faces:
            faces_data.append({
                'center': face.calc_center_median().copy(),
                'normal': face.normal.copy(),
                'size': face.calc_area() ** 0.5
            })
        bm.free()      
        # Add digits using stored data
        digits = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
        for i, stored_data in enumerate(faces_data[:len(digits)]):
            self.inset_digit(
                stored_data['center'], 
                stored_data['normal'], 
                stored_data['size'], 
                digits[i], 
                obj
            )
        
        return obj
    
    def create_d20(self, size=1.0):
        """Create an icosahedron (d20)."""
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=0, radius=size)
        obj = bpy.context.active_object
        obj.name = "D20"
        
        # Create materials BEFORE insetting digits so material assignment works
        if hasattr(self, 'face_color') and hasattr(self, 'digit_color'):
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # Store face data BEFORE any boolean operations
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        # Store all face data before modifying
        faces_data = []
        for face in bm.faces:
            faces_data.append({
                'center': face.calc_center_median().copy(),
                'normal': face.normal.copy(),
                'size': face.calc_area() ** 0.5
            })
        
        bm.free()
        
        # Add digits using stored data
        digits = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
        for i, stored_data in enumerate(faces_data[:len(digits)]):
            self.inset_digit(
                stored_data['center'],
                stored_data['normal'],
                stored_data['size'],
                digits[i],
                obj
            )
        
        return obj
    
    def setup_uv_mapping(self, obj):
        """Set up UV mapping for the dice object."""
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        
        # Select all
        bpy.ops.mesh.select_all(action='SELECT')
        
        # Smart UV project for better unwrapping
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
        
        bpy.ops.object.mode_set(mode='OBJECT')
    
    def create_materials(self, obj, face_color=(0.8, 0.8, 0.8, 1.0), digit_color=(1.0, 0.0, 0.0, 1.0)):
        """
        Create materials for faces and digits.
        Uses vertex colors to differentiate between face and digit areas.
        
        Args:
            obj: The dice object
            face_color: RGBA color for faces
            digit_color: RGBA color for digits
        """
        # Face material
        face_mat = bpy.data.materials.new(name=f"{obj.name}_Face")
        face_mat.use_nodes = True
        bsdf_face = face_mat.node_tree.nodes["Principled BSDF"]
        # Base Color expects RGBA (4 values) - ensure we have 4 values
        if len(face_color) >= 4:
            bsdf_face.inputs["Base Color"].default_value = face_color[:4]
        else:
            bsdf_face.inputs["Base Color"].default_value = (*face_color[:3], 1.0)
        bsdf_face.inputs["Metallic"].default_value = 0.3
        bsdf_face.inputs["Roughness"].default_value = 0.4
        
        # Digit material
        digit_mat = bpy.data.materials.new(name=f"{obj.name}_Digit")
        digit_mat.use_nodes = True
        bsdf_digit = digit_mat.node_tree.nodes["Principled BSDF"]
        # Base Color expects RGBA (4 values) - ensure we have 4 values
        if len(digit_color) >= 4:
            bsdf_digit.inputs["Base Color"].default_value = digit_color[:4]
        else:
            bsdf_digit.inputs["Base Color"].default_value = (*digit_color[:3], 1.0)
        bsdf_digit.inputs["Metallic"].default_value = 0.1
        bsdf_digit.inputs["Roughness"].default_value = 0.6
        
        # Assign both materials
        obj.data.materials.append(face_mat)
        obj.data.materials.append(digit_mat)
        
        # Create vertex color layer for material selection
        if not obj.data.vertex_colors:
            obj.data.vertex_colors.new(name="MaterialIndex")
        
        # Assign materials using vertex colors
        # This allows different materials on different parts
        # Users can manually paint or we can use geometry proximity
        # For now, assign face material to all faces
        obj.data.polygons.foreach_set("material_index", [0] * len(obj.data.polygons))
        
        # Note: To properly assign digit material to inset areas, you would need
        # to identify vertices/faces in the digit regions. This can be done by
        # checking vertex positions or using geometry nodes. For now, the materials
        # are set up and can be manually assigned in Blender's edit mode.
    
    def assign_digit_materials_final(self, obj, face_size_estimate):
        """Final pass to assign digit material to all inset faces."""
        # Ensure mesh is updated
        obj.data.update()
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='OBJECT')
        
        if len(obj.data.materials) < 2:
            return
        
        # Use bmesh to analyze all faces
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        
        # Calculate average face area
        total_area = sum(face.calc_area() for face in bm.faces)
        avg_area = total_area / len(bm.faces) if bm.faces else 0
        
        # Get object center (use mesh center, not location)
        bm.verts.ensure_lookup_table()
        if bm.verts:
            obj_center = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
        else:
            obj_center = Vector(obj.location)
        
        # Find all inset faces using very aggressive criteria
        # First, identify faces that are already marked as digit material
        already_inset = set()
        for face in bm.faces:
            if face.material_index == 1:
                already_inset.add(face.index)
        
        inset_faces = list(already_inset)
        
        # Get average vertex distance for comparison
        all_vert_distances = [(v.co - obj_center).length for v in bm.verts]
        overall_avg_distance = sum(all_vert_distances) / len(all_vert_distances) if all_vert_distances else 0
        
        # Very aggressive detection: find ALL possible inset faces
        for face in bm.faces:
            if face.index in already_inset:
                continue
                
            face_center = face.calc_center_median()
            face_area = face.calc_area()
            distance_to_center = (face_center - obj_center).length
            
            is_inset = False
            
            # Criterion 1: Small faces (very aggressive threshold)
            if face_area < avg_area * 0.8:  # Much more lenient
                is_inset = True
            
            # Criterion 2: Faces with normals pointing toward center (very lenient)
            if not is_inset and len(bm.verts) > 0:
                to_center = (obj_center - face_center)
                if to_center.length > 0:
                    to_center.normalize()
                    normal_alignment = face.normal.dot(to_center)
                    if normal_alignment > 0.1:  # Very lenient - any inward component
                        is_inset = True
            
            # Criterion 3: Small faces that are closer to center (very lenient)
            if not is_inset:
                if face_area < avg_area * 0.9 and distance_to_center < face_size_estimate * 1.5:
                    is_inset = True
            
            # Criterion 4: Check if face shares vertices with already identified inset faces (very aggressive)
            if not is_inset and already_inset:
                face_verts = set(v.index for v in face.verts)
                for inset_face_idx in already_inset:
                    inset_face = bm.faces[inset_face_idx]
                    inset_face_verts = set(v.index for v in inset_face.verts)
                    if face_verts & inset_face_verts:  # Share vertices
                        # Very lenient - if it shares vertices and is smaller, mark it
                        if face_area < avg_area * 1.0:
                            is_inset = True
                            break
            
            # Criterion 5: Check if vertices are closer to center (very lenient)
            if not is_inset:
                vert_distances = [(v.co - obj_center).length for v in face.verts]
                avg_vert_distance = sum(vert_distances) / len(vert_distances) if vert_distances else 0
                # Very lenient - if vertices are slightly closer and face is small
                if avg_vert_distance < overall_avg_distance * 1.0 and face_area < avg_area * 0.9:
                    is_inset = True
            
            # Criterion 6: Any small face near the center (catch-all)
            if not is_inset:
                if face_area < avg_area * 0.7 and distance_to_center < face_size_estimate * 1.2:
                    is_inset = True
            
            if is_inset:
                face.material_index = 1
                inset_faces.append(face.index)
        
        # Write bmesh back to mesh
        bm.to_mesh(obj.data)
        bm.free()
        
        # Update mesh
        obj.data.update()
        
        # Report results
        if inset_faces:
            self._report(f"Final pass: Assigned digit material to {len(inset_faces)} faces (total faces: {len(obj.data.polygons)})")
        else:
            self._report(f"Final pass: No inset faces found (total faces: {len(obj.data.polygons)})")
    
    def generate_dice(self, dice_type, size=1.0, face_color=(0.8, 0.8, 0.8, 1.0), 
                     digit_color=(1.0, 0.0, 0.0, 1.0), location=(0, 0, 0)):
        """
        Generate a dice of the specified type.
        
        Args:
            dice_type: One of 'd4', 'd6', 'd8', 'd10', 'd12', 'd20'
            size: Size of the dice
            face_color: RGBA color for faces
            digit_color: RGBA color for digits
            location: Location to place the dice
        """
        # Store colors for later material creation
        self.face_color = face_color
        self.digit_color = digit_color
        
        dice_creators = {
            'd4': self.create_d4,
            'd6': self.create_d6,
            'd8': self.create_d8,
            'd10': self.create_d10,
            'd12': self.create_d12,
            'd20': self.create_d20
        }
        
        if dice_type.lower() not in dice_creators:
            raise ValueError(f"Unknown dice type: {dice_type}")
        
        obj = dice_creators[dice_type.lower()](size)
        obj.location = location
        
        # Set up UV mapping
        self.setup_uv_mapping(obj)
        
        # Materials should already be created in the dice creation functions
        # But create them as a fallback if they weren't (e.g., if dice creation was called directly)
        if len(obj.data.materials) < 2:
            self.create_materials(obj, self.face_color, self.digit_color)
        
        # NOTE: Edge beveling is now applied BEFORE digit insets in each dice creation function
        # NOTE: Final pass disabled - we're only assigning materials to bottom faces during inset_digit
        # self.assign_digit_materials_final(obj, size)
        
        return obj


# Blender UI Integration
bl_info = {
    "name": "Dice Generator",
    "author": "Dice Generator",
    "version": (2, 0, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > Dice Generator",
    "description": "Generate polyhedral dice with inset digits",
    "category": "Mesh",
}


class DICE_OT_Generate(bpy.types.Operator):
    """Generate a dice with inset digits"""
    bl_idname = "dice.generate"
    bl_label = "Generate Dice"
    bl_options = {'REGISTER', 'UNDO'}
    
    dice_type: bpy.props.EnumProperty(
        name="Dice Type",
        description="Type of dice to generate",
        items=[
            ('d4', 'D4', 'Tetrahedron (4 faces)'),
            ('d6', 'D6', 'Cube (6 faces)'),
            ('d8', 'D8', 'Octahedron (8 faces)'),
            ('d10', 'D10', 'Pentagonal Trapezohedron (10 faces)'),
            ('d12', 'D12', 'Dodecahedron (12 faces)'),
            ('d20', 'D20', 'Icosahedron (20 faces)'),
        ],
        default='d6'
    )
    
    size: bpy.props.FloatProperty(
        name="Size",
        description="Size of the dice",
        default=1.0,
        min=0.1,
        max=10.0
    )
    
    digit_size: bpy.props.FloatProperty(
        name="Digit Size",
        description="Size of digits relative to face (0.0 to 1.0)",
        default=0.6,
        min=0.1,
        max=1.0
    )
    
    digit_depth: bpy.props.FloatProperty(
        name="Digit Depth",
        description="Depth of digit inset",
        default=0.05,
        min=0.01,
        max=0.5
    )
    
    face_color: bpy.props.FloatVectorProperty(
        name="Face Color",
        description="Color of the dice faces",
        default=(0.8, 0.8, 0.8, 1.0),
        min=0.0,
        max=1.0,
        subtype='COLOR',
        size=4
    )
    
    digit_color: bpy.props.FloatVectorProperty(
        name="Digit Color",
        description="Color of the digits",
        default=(1.0, 0.0, 0.0, 1.0),
        min=0.0,
        max=1.0,
        subtype='COLOR',
        size=4
    )
    
    font_path: bpy.props.StringProperty(
        name="Font Path",
        description="Path to custom font file (.ttf or .otf). Leave empty for default",
        default="",
        subtype='FILE_PATH'
    )
    
    location_x: bpy.props.FloatProperty(
        name="Location X",
        description="X location",
        default=0.0
    )
    
    location_y: bpy.props.FloatProperty(
        name="Location Y",
        description="Y location",
        default=0.0
    )
    
    location_z: bpy.props.FloatProperty(
        name="Location Z",
        description="Z location",
        default=0.0
    )
    
    def execute(self, context):
        # Create generator with report function (use lambda to preserve 'self' context)
        font_path = self.font_path if self.font_path else None
        generator = DiceGenerator(
            font_path=font_path,
            digit_depth=self.digit_depth,
            digit_size=self.digit_size,
            report_func=lambda msg_type, msg: self.report(msg_type, msg)
        )
        
        # Generate dice
        location = (self.location_x, self.location_y, self.location_z)
        generator.generate_dice(
            self.dice_type,
            size=self.size,
            face_color=tuple(self.face_color),
            digit_color=tuple(self.digit_color),
            location=location
        )
        self.report({'INFO'}, f"Generated {self.dice_type.upper()}")
        return {'FINISHED'}


class DICE_OT_GenerateAll(bpy.types.Operator):
    """Generate all dice types in a row"""
    bl_idname = "dice.generate_all"
    bl_label = "Generate All Dice"
    bl_options = {'REGISTER', 'UNDO'}
    
    size: bpy.props.FloatProperty(
        name="Size",
        description="Size of each dice",
        default=1.0,
        min=0.1,
        max=10.0
    )
    
    spacing: bpy.props.FloatProperty(
        name="Spacing",
        description="Spacing between dice",
        default=3.0,
        min=0.0,
        max=20.0
    )
    
    digit_size: bpy.props.FloatProperty(
        name="Digit Size",
        description="Size of digits relative to face (0.0 to 1.0)",
        default=0.6,
        min=0.1,
        max=1.0
    )
    
    digit_depth: bpy.props.FloatProperty(
        name="Digit Depth",
        description="Depth of digit inset",
        default=0.05,
        min=0.01,
        max=0.5
    )
    
    face_color: bpy.props.FloatVectorProperty(
        name="Face Color",
        description="Color of the dice faces",
        default=(0.8, 0.8, 0.8, 1.0),
        min=0.0,
        max=1.0,
        subtype='COLOR',
        size=4
    )
    
    digit_color: bpy.props.FloatVectorProperty(
        name="Digit Color",
        description="Color of the digits",
        default=(1.0, 0.0, 0.0, 1.0),
        min=0.0,
        max=1.0,
        subtype='COLOR',
        size=4
    )
    
    font_path: bpy.props.StringProperty(
        name="Font Path",
        description="Path to custom font file (.ttf or .otf). Leave empty for default",
        default="",
        subtype='FILE_PATH'
    )
    
    def execute(self, context):
        # Create generator with report function (use lambda to preserve 'self' context)
        font_path = self.font_path if self.font_path else None
        generator = DiceGenerator(
            font_path=font_path,
            digit_depth=self.digit_depth,
            digit_size=self.digit_size,
            report_func=lambda msg_type, msg: self.report(msg_type, msg)
        )
        
        # Generate all dice types
        dice_types = ['d4', 'd6', 'd8', 'd10', 'd12', 'd20']
        positions = [-self.spacing*2.5, -self.spacing*1.5, -self.spacing*0.5, 
                     self.spacing*0.5, self.spacing*1.5, self.spacing*2.5]
        
        for dice_type, x_pos in zip(dice_types, positions):
            generator.generate_dice(
                dice_type,
                size=self.size,
                face_color=tuple(self.face_color),
                digit_color=tuple(self.digit_color),
                location=(x_pos, 0, 0)
            )
        
        self.report({'INFO'}, "Generated all dice types")
        return {'FINISHED'}


class DICE_PT_Panel(bpy.types.Panel):
    """Creates a Panel in the 3D Viewport N-Panel"""
    bl_label = "Dice Generator"
    bl_idname = "DICE_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Dice Generator"
    
    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        # Show version info
        version_str = f"v{bl_info['version'][0]}.{bl_info['version'][1]}.{bl_info['version'][2]}"
        layout.label(text=f"Dice Generator {version_str}", icon='INFO')
        layout.separator()
        
        # Single dice generation
        box = layout.box()
        box.label(text="Generate Single Dice", icon='MESH_ICOSPHERE')
        
        op = box.operator("dice.generate", text="Generate Dice")
        op.dice_type = scene.dice_type
        op.size = scene.dice_size
        op.digit_size = scene.dice_digit_size
        op.digit_depth = scene.dice_digit_depth
        op.face_color = scene.dice_face_color
        op.digit_color = scene.dice_digit_color
        op.font_path = scene.dice_font_path
        op.location_x = scene.dice_location_x
        op.location_y = scene.dice_location_y
        op.location_z = scene.dice_location_z
        
        # Properties
        box.prop(scene, "dice_type")
        box.prop(scene, "dice_size")
        box.prop(scene, "dice_digit_size")
        box.prop(scene, "dice_digit_depth")
        box.prop(scene, "dice_face_color")
        box.prop(scene, "dice_digit_color")
        box.prop(scene, "dice_font_path")
        
        box.label(text="Location:")
        row = box.row()
        row.prop(scene, "dice_location_x")
        row.prop(scene, "dice_location_y")
        row.prop(scene, "dice_location_z")
        
        # Generate all
        box = layout.box()
        box.label(text="Generate All Dice", icon='MESH_DATA')
        
        op_all = box.operator("dice.generate_all", text="Generate All Types")
        op_all.size = scene.dice_all_size
        op_all.spacing = scene.dice_all_spacing
        op_all.digit_size = scene.dice_all_digit_size
        op_all.digit_depth = scene.dice_all_digit_depth
        op_all.face_color = scene.dice_all_face_color
        op_all.digit_color = scene.dice_all_digit_color
        op_all.font_path = scene.dice_all_font_path
        
        box.prop(scene, "dice_all_size")
        box.prop(scene, "dice_all_spacing")
        box.prop(scene, "dice_all_digit_size")
        box.prop(scene, "dice_all_digit_depth")
        box.prop(scene, "dice_all_face_color")
        box.prop(scene, "dice_all_digit_color")
        box.prop(scene, "dice_all_font_path")


# Properties for the UI
def register_properties():
    bpy.types.Scene.dice_type = bpy.props.EnumProperty(
        name="Dice Type",
        items=[
            ('d4', 'D4', 'Tetrahedron (4 faces)'),
            ('d6', 'D6', 'Cube (6 faces)'),
            ('d8', 'D8', 'Octahedron (8 faces)'),
            ('d10', 'D10', 'Pentagonal Trapezohedron (10 faces)'),
            ('d12', 'D12', 'Dodecahedron (12 faces)'),
            ('d20', 'D20', 'Icosahedron (20 faces)'),
        ],
        default='d6'
    )
    
    bpy.types.Scene.dice_size = bpy.props.FloatProperty(default=1.0, min=0.1, max=10.0)
    bpy.types.Scene.dice_digit_size = bpy.props.FloatProperty(default=0.6, min=0.1, max=1.0)
    bpy.types.Scene.dice_digit_depth = bpy.props.FloatProperty(default=0.05, min=0.01, max=0.5)
    bpy.types.Scene.dice_face_color = bpy.props.FloatVectorProperty(
        default=(0.8, 0.8, 0.8, 1.0), min=0.0, max=1.0, subtype='COLOR', size=4
    )
    bpy.types.Scene.dice_digit_color = bpy.props.FloatVectorProperty(
        default=(1.0, 0.0, 0.0, 1.0), min=0.0, max=1.0, subtype='COLOR', size=4
    )
    bpy.types.Scene.dice_font_path = bpy.props.StringProperty(default="", subtype='FILE_PATH')
    bpy.types.Scene.dice_location_x = bpy.props.FloatProperty(default=0.0)
    bpy.types.Scene.dice_location_y = bpy.props.FloatProperty(default=0.0)
    bpy.types.Scene.dice_location_z = bpy.props.FloatProperty(default=0.0)
    
    # Properties for "Generate All"
    bpy.types.Scene.dice_all_size = bpy.props.FloatProperty(default=1.0, min=0.1, max=10.0)
    bpy.types.Scene.dice_all_spacing = bpy.props.FloatProperty(default=3.0, min=0.0, max=20.0)
    bpy.types.Scene.dice_all_digit_size = bpy.props.FloatProperty(default=0.6, min=0.1, max=1.0)
    bpy.types.Scene.dice_all_digit_depth = bpy.props.FloatProperty(default=0.05, min=0.01, max=0.5)
    bpy.types.Scene.dice_all_face_color = bpy.props.FloatVectorProperty(
        default=(0.8, 0.8, 0.8, 1.0), min=0.0, max=1.0, subtype='COLOR', size=4
    )
    bpy.types.Scene.dice_all_digit_color = bpy.props.FloatVectorProperty(
        default=(1.0, 0.0, 0.0, 1.0), min=0.0, max=1.0, subtype='COLOR', size=4
    )
    bpy.types.Scene.dice_all_font_path = bpy.props.StringProperty(default="", subtype='FILE_PATH')


def unregister_properties():
    del bpy.types.Scene.dice_type
    del bpy.types.Scene.dice_size
    del bpy.types.Scene.dice_digit_size
    del bpy.types.Scene.dice_digit_depth
    del bpy.types.Scene.dice_face_color
    del bpy.types.Scene.dice_digit_color
    del bpy.types.Scene.dice_font_path
    del bpy.types.Scene.dice_location_x
    del bpy.types.Scene.dice_location_y
    del bpy.types.Scene.dice_location_z
    del bpy.types.Scene.dice_all_size
    del bpy.types.Scene.dice_all_spacing
    del bpy.types.Scene.dice_all_digit_size
    del bpy.types.Scene.dice_all_digit_depth
    del bpy.types.Scene.dice_all_face_color
    del bpy.types.Scene.dice_all_digit_color
    del bpy.types.Scene.dice_all_font_path


def register():
    register_properties()
    bpy.utils.register_class(DICE_OT_Generate)
    bpy.utils.register_class(DICE_OT_GenerateAll)
    bpy.utils.register_class(DICE_PT_Panel)


def unregister():
    bpy.utils.unregister_class(DICE_PT_Panel)
    bpy.utils.unregister_class(DICE_OT_GenerateAll)
    bpy.utils.unregister_class(DICE_OT_Generate)
    unregister_properties()


# For running as script (backward compatibility)
if __name__ == "__main__":
    # Check if running as addon or script
    try:
        # Try to register (if already registered, this will fail gracefully)
        register()
    except:
        # If registration fails, run as script
        # Clear existing mesh objects
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False, confirm=False)
        
        # Create generator
        generator = DiceGenerator(
            font_path=None,  # Set to path of .ttf or .otf file for custom font
            digit_depth=0.05,  # Increased depth for better visibility
            digit_size=0.6     # Increased size (60% of face) for better visibility
        )
        
        # Generate different dice types
        spacing = 3.0
        generator.generate_dice('d4', size=1.0, location=(-spacing*2.5, 0, 0))
        generator.generate_dice('d6', size=1.0, location=(-spacing*1.5, 0, 0))
        generator.generate_dice('d8', size=1.0, location=(-spacing*0.5, 0, 0))
        generator.generate_dice('d10', size=1.0, location=(spacing*0.5, 0, 0))
        generator.generate_dice('d12', size=1.0, location=(spacing*1.5, 0, 0))
        generator.generate_dice('d20', size=1.0, location=(spacing*2.5, 0, 0))
