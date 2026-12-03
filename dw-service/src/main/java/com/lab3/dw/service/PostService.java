package com.lab3.dw.service;

import com.lab3.common.dto.PostDto;
import com.lab3.dw.model.ChangelogEntry;
import com.lab3.dw.model.Post;
import com.lab3.dw.repository.PostRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.List;
import java.util.stream.Collectors;

@Service
@RequiredArgsConstructor
public class PostService {

    private final PostRepository postRepository;
    private final ChangelogService changelogService;

    public PostDto create(String userId, String text) {
        Post post = Post.builder()
                .userId(userId)
                .text(text)
                .likesCount(0)
                .createdAt(Instant.now())
                .build();
        Post saved = postRepository.save(post);
        PostDto dto = toDto(saved);
        changelogService.record("post", saved.getId(), ChangelogEntry.Operation.CREATE, dto);
        return dto;
    }

    public PostDto getById(String id) {
        return postRepository.findById(id)
                .map(this::toDto)
                .orElse(null);
    }

    public List<PostDto> getByUser(String userId, int page, int size) {
        // Paginare simplă
        return postRepository.findByUserIdOrderByCreatedAtDesc(userId)
                .stream()
                .skip((long) page * size)
                .limit(size)
                .map(this::toDto)
                .collect(Collectors.toList());
    }

    public List<PostDto> getAll(int page, int size) {
        return postRepository.findAll(Sort.by(Sort.Direction.DESC, "createdAt"))
                .stream()
                .skip((long) page * size)
                .limit(size)
                .map(this::toDto)
                .collect(Collectors.toList());
    }

    public PostDto update(String id, String text) {
        return postRepository.findById(id)
                .map(post -> {
                    post.setText(text);
                    Post saved = postRepository.save(post);
                    PostDto dto = toDto(saved);
                    changelogService.record("post", id, ChangelogEntry.Operation.UPDATE, dto);
                    return dto;
                })
                .orElse(null);
    }

    public void delete(String id) {
        postRepository.deleteById(id);
        changelogService.record("post", id, ChangelogEntry.Operation.DELETE, null);
    }

    public void like(String id) {
        postRepository.incrementLikes(id, 1);
        // Like-ul e o modificare → înregistrează
        PostDto dto = getById(id);
        changelogService.record("post", id, ChangelogEntry.Operation.UPDATE, dto);
    }

    private PostDto toDto(Post post) {
        return PostDto.builder()
                .id(post.getId())
                .userId(post.getUserId())
                .text(post.getText())
                .likesCount(post.getLikesCount())
                .createdAt(post.getCreatedAt())
                .comments(post.getComments().stream()
                        .map(c -> PostDto.CommentDto.builder()
                                .userId(c.getUserId())
                                .text(c.getText())
                                .createdAt(c.getCreatedAt())
                                .build())
                        .collect(Collectors.toList()))
                .build();
    }
}
